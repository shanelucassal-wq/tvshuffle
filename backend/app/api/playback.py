"""Guide, home, slot actions and playback hand-off.

TVShuffle never fakes playback: for providers without an API the client opens the app (Android) or shows
instructions (Roku), and the user confirms afterwards with 'Did you finish?'."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.history import advance_channels_for
from app.db import get_db, utcnow
from app.deps import get_device, get_profile
from app.errors import ApiError
from app.models import (
    Channel,
    ChannelItem,
    Device,
    Episode,
    LibraryEntry,
    PlaybackSession,
    Profile,
    ProviderCapability,
    ProviderLinkTemplate,
    Schedule,
    ScheduleItem,
    Show,
)
from app.schemas import (
    Guide,
    Home,
    HomeChannel,
    PendingConfirmation,
    PlaybackPlan,
    PlaybackResolve,
    Platform,
    SessionOut,
    SessionOutcome,
    SessionStart,
    Slot,
)
from app.security import as_utc
from app.services import engine
from app.services import library as lib
from app.api.providers import summarize
from app.services.views import SlotBuilder, next_start, slots_for_profile

router = APIRouter(tags=["programming"])
PENDING_WINDOW = timedelta(hours=12)


def own_slot(db: Session, profile: Profile, slot_id: str) -> ScheduleItem:
    s = db.get(ScheduleItem, slot_id)
    if s is None or db.get(Schedule, s.schedule_id).channel.profile_id != profile.id:
        raise ApiError(404, "not_found", "Slot not found")
    return s


def episode_label(db: Session, ep: Episode) -> str:
    show = db.get(Show, ep.show_id)
    num = f"S{ep.season_number}E{ep.episode_number}" if ep.episode_number is not None else f"S{ep.season_number} special"
    return f"{show.title} {num}"


@router.get("/guide", response_model=Guide)
def guide(
    from_: datetime | None = Query(None, alias="from"), to: datetime | None = None,
    profile: Profile = Depends(get_profile), db: Session = Depends(get_db),
) -> Guide:
    start = from_ or utcnow()
    end = to or start + timedelta(days=1)
    if end - start > timedelta(days=8):
        raise ApiError(422, "validation_error", "Guide range is limited to 8 days")
    build = SlotBuilder(db, profile.id)
    return Guide(slots=[build(s) for s in slots_for_profile(db, profile.id, start, end)])


def pending_confirmation(db: Session, profile: Profile) -> PendingConfirmation | None:
    s = db.scalar(
        select(PlaybackSession).where(
            PlaybackSession.profile_id == profile.id, PlaybackSession.outcome.is_(None),
            PlaybackSession.plan_type != "in_app", PlaybackSession.started_at >= utcnow() - PENDING_WINDOW,
        ).order_by(PlaybackSession.started_at.desc())
    )
    if s is None:
        return None
    ep = db.get(Episode, s.item_id)
    return PendingConfirmation(session_id=s.id, title=episode_label(db, ep) if ep else "your last show", slot_id=s.schedule_item_id)


@router.get("/home", response_model=Home)
def home(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> Home:
    now = utcnow()
    slots = slots_for_profile(db, profile.id, now, now + timedelta(days=8), states=("planned", "playing"))
    build = SlotBuilder(db, profile.id)
    current = next((s for s in slots if as_utc(s.starts_at) <= now < as_utc(s.ends_at_estimated)), None)
    if current is None:
        # Nothing on air this minute: the next thing scheduled, or a leftover from tonight's running block.
        current = slots[0] if slots else None
    rest = [s for s in slots if s is not current][:5]
    channels = list(db.scalars(select(Channel).where(Channel.profile_id == profile.id).order_by(Channel.created_at)))
    return Home(
        now=build(current) if current else None,
        up_next=[build(s) for s in rest],
        channels=[HomeChannel(id=c.id, name=c.name, next_start=next_start(db, c)) for c in channels],
        pending_confirmation=pending_confirmation(db, profile),
        timezone=profile.timezone,
    )


@router.post("/slots/{slot_id}/skip", response_model=Guide)
def skip_slot(slot_id: str, profile: Profile = Depends(get_profile), device: Device = Depends(get_device),
              db: Session = Depends(get_db)) -> Guide:
    """Skip this episode: records it as skipped, advances the show, and recalculates the future."""
    s = own_slot(db, profile, slot_id)
    if s.state in ("completed", "skipped"):
        raise ApiError(409, "conflict", f"Slot is already {s.state}")
    s.state = "skipped"
    ep = db.get(Episode, s.item_id)
    lib.record(db, profile, ep.id, "skipped", "user_confirmed", device, schedule_item_id=s.id)
    db.flush()
    advance_channels_for(db, profile.id, ep)
    engine.regenerate_profile(db, profile.id)
    db.commit()
    build = SlotBuilder(db, profile.id)
    now = utcnow()
    return Guide(slots=[build(x) for x in slots_for_profile(db, profile.id, now, now + timedelta(days=1))])


@router.get("/playback/resolve", response_model=PlaybackResolve)
def resolve(
    item_id: str, platform: Platform, item_type: str = "episode",
    profile: Profile = Depends(get_profile), db: Session = Depends(get_db),
) -> PlaybackResolve:
    ep = db.get(Episode, item_id)
    if ep is None or item_type != "episode":
        raise ApiError(404, "not_found", "Item not found")
    show = db.get(Show, ep.show_id)
    entry = db.scalar(select(LibraryEntry).where(LibraryEntry.profile_id == profile.id, LibraryEntry.show_id == show.id))
    prov = entry.preferred_provider if entry else None
    label = f"Season {ep.season_number}, Episode {ep.episode_number}" if ep.episode_number is not None else f"Season {ep.season_number} special"
    app_name = prov.name if prov else "the service that has it"
    manual = PlaybackPlan(type="manual", instructions={
        "app": prov.name if prov else None, "show": show.title, "season": ep.season_number, "episode": ep.episode_number,
        "episode_title": ep.title,
        "text": f"Open {app_name}, find {show.title}, and play {label}" + (f" ({ep.title})." if ep.title else "."),
    })
    plans: list[PlaybackPlan] = []
    if prov is None:
        return PlaybackResolve(plans=[manual], capability_summary="No streaming service is set for this show. Choose one in My Shows.")
    cap = db.scalar(select(ProviderCapability).where(ProviderCapability.provider_id == prov.id, ProviderCapability.platform == platform))
    if platform in ("android_tv", "google_tv") and cap and cap.deep_link not in ("no", "policy_no"):
        tpl = db.scalar(select(ProviderLinkTemplate).where(
            ProviderLinkTemplate.provider_id == prov.id, ProviderLinkTemplate.platform == platform,
            ProviderLinkTemplate.level == "app", ProviderLinkTemplate.status != "broken"))
        if tpl and tpl.package_name:
            plans.append(PlaybackPlan(type="open_app", android_package=tpl.package_name, verified=tpl.status == "verified"))
    plans.append(manual)
    return PlaybackResolve(plans=plans, capability_summary=summarize(prov, cap))


@router.post("/playback/sessions", response_model=SessionOut, status_code=201)
def start_session(body: SessionStart, profile: Profile = Depends(get_profile), device: Device = Depends(get_device),
                  db: Session = Depends(get_db)) -> SessionOut:
    ep = db.get(Episode, body.item_id)
    if ep is None:
        raise ApiError(404, "not_found", "Item not found")
    slot = own_slot(db, profile, body.slot_id) if body.slot_id else None
    if slot and slot.item_id != ep.id:
        raise ApiError(422, "validation_error", "Slot does not hold that item")
    # Any earlier unanswered hand-off is superseded.
    for old in db.scalars(select(PlaybackSession).where(PlaybackSession.profile_id == profile.id, PlaybackSession.outcome.is_(None))):
        old.outcome, old.ended_at = "unknown", utcnow()
    sess = PlaybackSession(profile_id=profile.id, device_id=device.id, schedule_item_id=slot.id if slot else None,
                           item_type="episode", item_id=ep.id, plan_type=body.plan_type, started_at=utcnow())
    db.add(sess)
    if slot and slot.state == "planned":
        slot.state = "playing"
    lib.record(db, profile, ep.id, "started", "inferred", device, schedule_item_id=slot.id if slot else None)
    db.commit()
    return SessionOut(session_id=sess.id)


@router.post("/playback/sessions/{session_id}/outcome", status_code=204)
def session_outcome(session_id: str, body: SessionOutcome, profile: Profile = Depends(get_profile),
                    device: Device = Depends(get_device), db: Session = Depends(get_db)) -> None:
    """The user's answer to 'Did you finish?'. Only 'completed' marks the episode watched."""
    sess = db.get(PlaybackSession, session_id)
    if sess is None or sess.profile_id != profile.id:
        raise ApiError(404, "not_found", "Session not found")
    sess.outcome, sess.ended_at = body.outcome, utcnow()
    slot = db.get(ScheduleItem, sess.schedule_item_id) if sess.schedule_item_id else None
    ep = db.get(Episode, sess.item_id)
    if body.outcome == "completed":
        lib.record(db, profile, ep.id, "completed", "user_confirmed", device, schedule_item_id=slot.id if slot else None)
        if slot:
            slot.state = "completed"
        db.flush()
        advance_channels_for(db, profile.id, ep)
    else:
        if body.outcome == "partial":
            lib.record(db, profile, ep.id, "in_progress", "user_confirmed", device, schedule_item_id=slot.id if slot else None)
        if slot and slot.state == "playing":
            slot.state = "planned"
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()
