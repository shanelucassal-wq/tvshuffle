from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.deps import get_profile
from app.errors import ApiError
from app.models import Channel, ChannelItem, Episode, Franchise, LibraryEntry, Profile, Schedule, YouTubeFollow
from app.schemas import (
    ChannelIn,
    ChannelItemIn,
    ChannelItemUpdate,
    ChannelOut,
    ChannelUpdate,
    CursorJump,
    PauseRequest,
    ReorderRequest,
    ScheduleIn,
    ScheduleOut,
    ScheduleUpdate,
)
from app.services import engine
from app.services.views import channel_out, schedule_out

router = APIRouter(tags=["channels"])
MAX_CHANNELS, MAX_ITEMS = 50, 50


def get_channel(db: Session, profile: Profile, channel_id: str) -> Channel:
    ch = db.get(Channel, channel_id)
    if ch is None or ch.profile_id != profile.id:
        raise ApiError(404, "not_found", "Channel not found")
    return ch


def get_item(db: Session, ch: Channel, item_id: str) -> ChannelItem:
    item = db.get(ChannelItem, item_id)
    if item is None or item.channel_id != ch.id:
        raise ApiError(404, "not_found", "Channel item not found")
    return item


def get_schedule(db: Session, profile: Profile, schedule_id: str) -> Schedule:
    s = db.get(Schedule, schedule_id)
    if s is None or s.channel.profile_id != profile.id:
        raise ApiError(404, "not_found", "Schedule not found")
    return s


def _commit_regen(db: Session, ch: Channel, replan_running: bool = False) -> None:
    db.flush()
    db.refresh(ch)
    engine.regenerate_channel(db, ch, replan_running=replan_running)
    db.commit()
    db.refresh(ch)


@router.get("/channels", response_model=list[ChannelOut])
def list_channels(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[ChannelOut]:
    # Binge channels are managed on /binge and stay out of My Channels.
    chans = [c for c in db.scalars(select(Channel).where(Channel.profile_id == profile.id).order_by(Channel.created_at))
             if not (c.rotation_params_json or {}).get("binge")]
    for ch in chans:
        engine.ensure_fresh(db, ch)
    db.commit()
    return [channel_out(db, c) for c in chans]


@router.post("/channels", response_model=ChannelOut, status_code=201)
def create_channel(body: ChannelIn, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ChannelOut:
    count = len(list(db.scalars(select(Channel.id).where(Channel.profile_id == profile.id))))
    if count >= MAX_CHANNELS:
        raise ApiError(409, "limit_reached", f"A profile can have at most {MAX_CHANNELS} channels")
    ch = Channel(profile_id=profile.id, name=body.name, description=body.description, rotation_rule=body.rotation_rule)
    db.add(ch)
    db.flush()
    sched = body.schedule or ScheduleIn()
    db.add(Schedule(channel_id=ch.id, **sched.model_dump()))
    _commit_regen(db, ch)
    return channel_out(db, ch)


@router.get("/channels/{channel_id}", response_model=ChannelOut)
def read_channel(channel_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ChannelOut:
    ch = get_channel(db, profile, channel_id)
    engine.ensure_fresh(db, ch)
    db.commit()
    return channel_out(db, ch)


@router.patch("/channels/{channel_id}", response_model=ChannelOut)
def update_channel(channel_id: str, body: ChannelUpdate, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ChannelOut:
    ch = get_channel(db, profile, channel_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(ch, k, v)
    _commit_regen(db, ch)
    return channel_out(db, ch)


@router.delete("/channels/{channel_id}", status_code=204)
def delete_channel(channel_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> None:
    db.delete(get_channel(db, profile, channel_id))
    db.commit()


@router.post("/channels/{channel_id}/items", response_model=ChannelOut, status_code=201)
def add_item(channel_id: str, body: ChannelItemIn, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ChannelOut:
    ch = get_channel(db, profile, channel_id)
    if body.source_type == "youtube_channel":
        followed = db.scalar(select(YouTubeFollow).where(
            YouTubeFollow.profile_id == profile.id, YouTubeFollow.channel_id == body.source_id))
        if followed is None:
            raise ApiError(422, "not_followed", "Add the YouTube channel on the YouTube screen first")
    elif body.source_type == "franchise":
        if db.get(Franchise, body.source_id) is None:
            raise ApiError(422, "not_found", "That franchise doesn't exist")
    else:
        entry = db.scalar(select(LibraryEntry).where(
            LibraryEntry.profile_id == profile.id, LibraryEntry.show_id == body.source_id, LibraryEntry.status != "removed"))
        if entry is None:
            raise ApiError(422, "not_in_library", "Add the show to My Shows first")
    if len(ch.items) >= MAX_ITEMS:
        raise ApiError(409, "limit_reached", f"A channel can have at most {MAX_ITEMS} shows")
    pos = max((i.position for i in ch.items), default=-1) + 1
    item = ChannelItem(channel_id=ch.id, position=pos, source_type=body.source_type, source_id=body.source_id,
                       chronology_mode=body.chronology_mode, weight=body.weight, block_size=body.block_size,
                       progression_rule_json={"skip_watched": body.skip_watched})
    db.add(item)
    db.flush()
    engine.ensure_cursor(db, item, profile.id)
    _commit_regen(db, ch)
    return channel_out(db, ch)


@router.patch("/channels/{channel_id}/items/{item_id}", response_model=ChannelOut)
def update_item(channel_id: str, item_id: str, body: ChannelItemUpdate, profile: Profile = Depends(get_profile),
                db: Session = Depends(get_db)) -> ChannelOut:
    ch = get_channel(db, profile, channel_id)
    item = get_item(db, ch, item_id)
    data = body.model_dump(exclude_unset=True)
    if "skip_watched" in data:
        item.progression_rule_json = {**(item.progression_rule_json or {}), "skip_watched": data.pop("skip_watched")}
    for k, v in data.items():
        if v is not None:
            setattr(item, k, v)
    _commit_regen(db, ch)
    return channel_out(db, ch)


@router.delete("/channels/{channel_id}/items/{item_id}", response_model=ChannelOut)
def remove_item(channel_id: str, item_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ChannelOut:
    ch = get_channel(db, profile, channel_id)
    db.delete(get_item(db, ch, item_id))
    _commit_regen(db, ch)
    return channel_out(db, ch)


@router.put("/channels/{channel_id}/items/order", response_model=ChannelOut)
def reorder(channel_id: str, body: ReorderRequest, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ChannelOut:
    ch = get_channel(db, profile, channel_id)
    current = {i.id: i for i in ch.items}
    if sorted(body.item_ids) != sorted(current):
        raise ApiError(422, "validation_error", "item_ids must list every item in the channel exactly once")
    for pos, iid in enumerate(body.item_ids):
        current[iid].position = pos
    _commit_regen(db, ch, replan_running=True)  # takes effect tonight, not just tomorrow
    return channel_out(db, ch)


@router.post("/channels/{channel_id}/items/{item_id}/cursor", response_model=ChannelOut)
def jump_cursor(channel_id: str, item_id: str, body: CursorJump, profile: Profile = Depends(get_profile),
                db: Session = Depends(get_db)) -> ChannelOut:
    """Manual override: make this show continue from a specific episode."""
    ch = get_channel(db, profile, channel_id)
    item = get_item(db, ch, item_id)
    if engine.is_youtube(item):
        raise ApiError(422, "validation_error", "YouTube channels always play their newest unwatched videos")
    eps = engine.item_episodes(db, item, profile.id)
    ids = [e.id for e in eps]
    if body.episode_id not in ids:
        raise ApiError(422, "validation_error", "That episode isn't part of this show's order")
    cur = engine.ensure_cursor(db, item, profile.id)
    engine.set_cursor_index(cur, eps, ids.index(body.episode_id))
    # Jumping is explicit: let this show replay episodes even if they were watched before.
    item.progression_rule_json = {**(item.progression_rule_json or {}), "skip_watched": False}
    _commit_regen(db, ch)
    return channel_out(db, ch)


@router.get("/channels/{channel_id}/schedules", response_model=list[ScheduleOut])
def list_schedules(channel_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[ScheduleOut]:
    return [schedule_out(s) for s in get_channel(db, profile, channel_id).schedules]


@router.post("/channels/{channel_id}/schedules", response_model=ScheduleOut, status_code=201)
def add_schedule(channel_id: str, body: ScheduleIn, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ScheduleOut:
    ch = get_channel(db, profile, channel_id)
    s = Schedule(channel_id=ch.id, **body.model_dump())
    db.add(s)
    _commit_regen(db, ch)
    return schedule_out(s)


@router.patch("/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(schedule_id: str, body: ScheduleUpdate, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ScheduleOut:
    s = get_schedule(db, profile, schedule_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None or k == "block_duration_minutes":
            setattr(s, k, v)
    engine.clear_future(db, s)
    _commit_regen(db, s.channel)
    return schedule_out(s)


@router.delete("/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> None:
    s = get_schedule(db, profile, schedule_id)
    ch = s.channel
    db.delete(s)
    _commit_regen(db, ch)


@router.post("/schedules/{schedule_id}/pause", response_model=ScheduleOut)
def pause(schedule_id: str, body: PauseRequest, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ScheduleOut:
    s = get_schedule(db, profile, schedule_id)
    s.paused_from, s.paused_until = utcnow(), body.until
    _commit_regen(db, s.channel)
    return schedule_out(s)


@router.post("/schedules/{schedule_id}/resume", response_model=ScheduleOut)
def resume(schedule_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ScheduleOut:
    s = get_schedule(db, profile, schedule_id)
    s.paused_from = s.paused_until = None
    _commit_regen(db, s.channel)
    return schedule_out(s)
