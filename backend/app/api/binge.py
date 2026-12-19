"""Binge mode: play one show (or franchise) back to back, then go back to the regular schedule.

A binge is a hidden channel with one item and an "anytime" schedule, so the TV apps' existing Watch, Skip,
"Did you finish?" and Up next flows work unchanged. It starts where the regular channels are for that show, and
every episode watched during the binge moves those channels on too (history advances every item that plays it),
so stopping the binge leaves the regular schedule on the next unwatched episode."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_profile
from app.errors import ApiError
from app.models import Channel, ChannelItem, Franchise, LibraryEntry, Profile, Schedule, Show
from app.schemas import ChannelOut
from app.services import engine
from app.services.views import channel_out

router = APIRouter(tags=["binge"])


class BingeIn(BaseModel):
    source_type: str = Field("show", pattern="^(show|franchise)$")
    source_id: str
    chronology_mode: str | None = Field(None, pattern="^(broadcast|story|franchise)$",
                                        description="Default: the order the show/franchise uses in your channels")


class BingeOut(BaseModel):
    active: bool
    title: str | None = None
    channel: ChannelOut | None = None


def is_binge(ch: Channel) -> bool:
    return bool((ch.rotation_params_json or {}).get("binge"))


def binge_channels(db: Session, profile_id: str) -> list[Channel]:
    return [c for c in db.scalars(select(Channel).where(Channel.profile_id == profile_id)) if is_binge(c)]


def _out(db: Session, ch: Channel | None) -> BingeOut:
    if ch is None:
        return BingeOut(active=False)
    return BingeOut(active=True, title=(ch.rotation_params_json or {}).get("title"), channel=channel_out(db, ch))


@router.get("/binge", response_model=BingeOut)
def current(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> BingeOut:
    chans = binge_channels(db, profile.id)
    if chans:
        engine.ensure_fresh(db, chans[0])
        db.commit()
    return _out(db, chans[0] if chans else None)


@router.post("/binge", response_model=BingeOut, status_code=201)
def start(body: BingeIn, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> BingeOut:
    if body.source_type == "franchise":
        f = db.get(Franchise, body.source_id)
        if f is None:
            raise ApiError(404, "not_found", "That franchise doesn't exist")
        title = f.name
    else:
        entry = db.scalar(select(LibraryEntry).where(
            LibraryEntry.profile_id == profile.id, LibraryEntry.show_id == body.source_id, LibraryEntry.status != "removed"))
        if entry is None:
            raise ApiError(422, "not_in_library", "Add the show to My Shows first")
        title = db.get(Show, body.source_id).title
    # The regular channel items that play the same thing: copy their order and rules, and start where the furthest is.
    regular = [i for i in db.scalars(select(ChannelItem).join(Channel).where(
        Channel.profile_id == profile.id, ChannelItem.source_type == body.source_type,
        ChannelItem.source_id == body.source_id)) if not is_binge(i.channel)]
    mode = body.chronology_mode or (regular[0].chronology_mode if regular else
                                     ("franchise" if body.source_type == "franchise" else "broadcast"))
    rules = dict(regular[0].progression_rule_json or {}) if regular else {}
    for old in binge_channels(db, profile.id):
        db.delete(old)
    db.flush()
    ch = Channel(profile_id=profile.id, name=f"Binge: {title}", rotation_params_json={"binge": True, "title": title})
    db.add(ch)
    db.flush()
    db.add(Schedule(channel_id=ch.id, kind="anytime", start_time_local="00:00"))
    item = ChannelItem(channel_id=ch.id, position=0, source_type=body.source_type, source_id=body.source_id,
                       chronology_mode=mode, progression_rule_json=rules)
    db.add(item)
    db.flush()
    cur = engine.ensure_cursor(db, item, profile.id)
    eps = engine.item_episodes(db, item, profile.id)
    furthest = None
    for r in regular:
        if r.chronology_mode != mode:
            continue
        rc = engine.ensure_cursor(db, r, profile.id)
        idx = engine.cursor_index(eps, rc)
        furthest = idx if furthest is None else max(furthest, idx)
    if furthest is not None:
        engine.set_cursor_index(cur, eps, furthest)
    db.flush()
    db.refresh(ch)
    engine.regenerate_channel(db, ch)
    db.commit()
    db.refresh(ch)
    return _out(db, ch)


@router.delete("/binge", response_model=BingeOut)
def stop(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> BingeOut:
    for ch in binge_channels(db, profile.id):
        db.delete(ch)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()
    return BingeOut(active=False)
