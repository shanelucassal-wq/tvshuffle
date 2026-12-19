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
    YouTubeChannel,
    YouTubeVideo,
)
from app.schemas import (
    Guide,
    Home,
    HomeChannel,
    PendingConfirmation,
    PlaybackPlan,
    PlaybackResolve,
    Platform,
    RemoteLaunchIn,
    RemoteLaunchOut,
    SessionOut,
    SessionOutcome,
    SessionStart,
    Slot,
)
from app.security import as_utc
from app.services import engine
from app.services import roku_autopilot, service_links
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


def find_item(db: Session, item_id: str) -> tuple[str, Episode | YouTubeVideo]:
    ep = db.get(Episode, item_id)
    if ep is not None:
        return "episode", ep
    v = db.get(YouTubeVideo, item_id)
    if v is not None:
        return "youtube_video", v
    raise ApiError(404, "not_found", "Item not found")


def item_label(db: Session, kind: str, item) -> str:
    return episode_label(db, item) if kind == "episode" else item.title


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
    try:
        kind, it = find_item(db, s.item_id)
        title = item_label(db, kind, it)
    except ApiError:
        title = "your last show"
    return PendingConfirmation(session_id=s.id, title=title, slot_id=s.schedule_item_id)


@router.get("/home", response_model=Home)
def home(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> Home:
    now = utcnow()
    slots = slots_for_profile(db, profile.id, now, now + timedelta(days=8), states=("planned", "playing"))
    build = SlotBuilder(db, profile.id)
    from app.api.binge import binge_channels

    binge_sched = {sc.id for ch in binge_channels(db, profile.id) for sc in ch.schedules}
    if binge_sched:
        # While bingeing, the binge comes first: its next episode is "Now" and the rest of it is "Up next".
        slots = [s for s in slots if s.schedule_id in binge_sched] + [s for s in slots if s.schedule_id not in binge_sched]
    current = slots[0] if binge_sched and slots else \
        next((s for s in slots if as_utc(s.starts_at) <= now < as_utc(s.ends_at_estimated)), None)
    if current is None:
        # Nothing on air this minute: the next thing scheduled, or a leftover from tonight's running block.
        current = slots[0] if slots else None
    rest = [s for s in slots if s is not current][:5]
    channels = [c for c in db.scalars(select(Channel).where(Channel.profile_id == profile.id).order_by(Channel.created_at))
                if not (c.rotation_params_json or {}).get("binge")]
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
    kind, it = find_item(db, s.item_id)
    lib.record(db, profile, it.id, "skipped", "user_confirmed", device, schedule_item_id=s.id, item_type=kind)
    db.flush()
    if kind == "episode":
        advance_channels_for(db, profile.id, it)
    engine.regenerate_profile(db, profile.id)
    db.commit()
    build = SlotBuilder(db, profile.id)
    now = utcnow()
    return Guide(slots=[build(x) for x in slots_for_profile(db, profile.id, now, now + timedelta(days=1))])


@router.get("/playback/resolve", response_model=PlaybackResolve)
def resolve(
    item_id: str, platform: Platform, item_type: str | None = None,
    profile: Profile = Depends(get_profile), device: Device = Depends(get_device), db: Session = Depends(get_db),
) -> PlaybackResolve:
    kind, ep = find_item(db, item_id)
    if item_type and item_type != kind:
        raise ApiError(404, "not_found", "Item not found")
    if platform == "roku" and device.platform == "roku" and device.autopilot and device.lan_ip:
        res = _resolve_youtube(db, ep, platform) if kind == "youtube_video" else None
        plans = res.plans if res else []
        if res is None:
            res = resolve_episode(db, profile, ep, platform)
            plans = res.plans
        return PlaybackResolve(plans=[PlaybackPlan(type="open_app", verified=False), *plans],
                               capability_summary="Autopilot: your PC opens the app on this Roku and starts the next program when this one ends.")
    if kind == "youtube_video":
        return _resolve_youtube(db, ep, platform)
    return resolve_episode(db, profile, ep, platform)


def resolve_episode(db: Session, profile: Profile, ep: Episode, platform: str) -> PlaybackResolve:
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
            # A service link saved on the admin page comes first; with none saved the plans are exactly as before.
            ep_link = service_links.find(db, show.id, prov.id, ep.id)
            link = ep_link or service_links.find(db, show.id, prov.id, None)
            if link:
                plans.append(PlaybackPlan(type="deep_link", android_package=tpl.package_name,
                                          uri=service_links.android_uri(prov.slug, link, ep_link is not None),
                                          link_level="episode" if ep_link else "series", verified=False))
            plans.append(PlaybackPlan(type="open_app", android_package=tpl.package_name, verified=tpl.status == "verified"))
    plans.append(manual)
    return PlaybackResolve(plans=plans, capability_summary=summarize(prov, cap))


def _resolve_youtube(db: Session, v: YouTubeVideo, platform: str) -> PlaybackResolve:
    ytc = db.get(YouTubeChannel, v.channel_id)
    manual = PlaybackPlan(type="manual", instructions={
        "app": "YouTube", "show": ytc.title, "episode_title": v.title,
        "text": f"Open the YouTube app and search for \"{v.title}\" from {ytc.title}.",
    })
    if platform in ("android_tv", "google_tv"):
        return PlaybackResolve(
            plans=[PlaybackPlan(type="in_app", youtube_video_id=v.youtube_id, verified=False), manual],
            capability_summary="Plays inside TVShuffle with YouTube's own player, then moves on to the next program.")
    return PlaybackResolve(plans=[manual], capability_summary=(
        "Roku can't play YouTube inside another app, and Roku rules don't let TVShuffle open the YouTube app. "
        "Watch it in the YouTube app, then tell TVShuffle you finished."))


@router.post("/playback/remote-launch", response_model=RemoteLaunchOut)
def remote_launch(body: RemoteLaunchIn, profile: Profile = Depends(get_profile), device: Device = Depends(get_device),
                  db: Session = Depends(get_db)) -> RemoteLaunchOut:
    """Roku Autopilot: the PC opens this program's app on the calling Roku and watches for the end."""
    slot = own_slot(db, profile, body.slot_id)
    if body.device_id and device.platform == "web":
        target = db.get(Device, body.device_id)
        if target is None or target.user_id != device.user_id or target.revoked_at is not None or target.platform != "roku":
            raise ApiError(404, "not_found", "Roku not found")
        device = target
    return RemoteLaunchOut(**roku_autopilot.start(db, device, profile, slot))


@router.get("/playback/next", response_model=Slot | None)
def next_slot(channel_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> Slot | None:
    """The next unplayed program on a channel: what an automatic player should play after the current one."""
    now = utcnow()
    for s in slots_for_profile(db, profile.id, now, now + timedelta(days=8), states=("planned",)):
        sch = db.get(Schedule, s.schedule_id)
        if sch.channel_id == channel_id:
            return SlotBuilder(db, profile.id)(s)
    return None


@router.post("/playback/sessions", response_model=SessionOut, status_code=201)
def start_session(body: SessionStart, profile: Profile = Depends(get_profile), device: Device = Depends(get_device),
                  db: Session = Depends(get_db)) -> SessionOut:
    kind, ep = find_item(db, body.item_id)
    if body.item_type and body.item_type != kind:
        raise ApiError(404, "not_found", "Item not found")
    slot = own_slot(db, profile, body.slot_id) if body.slot_id else None
    if slot and slot.item_id != ep.id:
        raise ApiError(422, "validation_error", "Slot does not hold that item")
    # Any earlier unanswered hand-off is superseded.
    for old in db.scalars(select(PlaybackSession).where(PlaybackSession.profile_id == profile.id, PlaybackSession.outcome.is_(None))):
        old.outcome, old.ended_at = "unknown", utcnow()
    sess = PlaybackSession(profile_id=profile.id, device_id=device.id, schedule_item_id=slot.id if slot else None,
                           item_type=kind, item_id=ep.id, plan_type=body.plan_type, started_at=utcnow())
    db.add(sess)
    if slot and slot.state == "planned":
        slot.state = "playing"
    lib.record(db, profile, ep.id, "started", "inferred", device, schedule_item_id=slot.id if slot else None, item_type=kind)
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
    kind, ep = find_item(db, sess.item_id)
    source = "player_reported" if body.reported_by == "player" else "user_confirmed"
    if body.outcome == "completed":
        lib.record(db, profile, ep.id, "completed", source, device, schedule_item_id=slot.id if slot else None, item_type=kind)
        if slot:
            slot.state = "completed"
        db.flush()
        if kind == "episode":
            advance_channels_for(db, profile.id, ep)
    else:
        if body.outcome == "partial":
            lib.record(db, profile, ep.id, "in_progress", source, device, schedule_item_id=slot.id if slot else None, item_type=kind)
        if slot and slot.state == "playing":
            slot.state = "planned"
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()
