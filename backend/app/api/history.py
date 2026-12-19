from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_device, get_profile
from app.errors import ApiError
from app.models import Channel, ChannelItem, Device, Episode, Profile, Show, ViewingHistory, YouTubeVideo
from app.schemas import HistoryMark, HistoryMarkShowUpTo, HistoryOut
from app.services import engine
from app.services import library as lib

router = APIRouter(tags=["history"])


def _episode(db: Session, episode_id: str) -> Episode:
    ep = db.get(Episode, episode_id)
    if ep is None:
        raise ApiError(404, "not_found", "Episode not found")
    return ep


def advance_channels_for(db: Session, profile_id: str, ep: Episode) -> None:
    """A finished or skipped episode moves every channel item that plays it past it: the show's own items, and
    franchise items or other shows' items that include it (crossover parts)."""
    items = db.scalars(
        select(ChannelItem).join(Channel).where(
            Channel.profile_id == profile_id, ChannelItem.source_type.in_(("show", "franchise")))
    )
    for item in items:
        engine.advance_past(db, item, profile_id, ep.id)  # does nothing when the item doesn't play this episode


@router.get("/history", response_model=list[HistoryOut])
def history(
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    profile: Profile = Depends(get_profile),
    db: Session = Depends(get_db),
) -> list[HistoryOut]:
    q = select(ViewingHistory).where(ViewingHistory.profile_id == profile.id)
    if from_:
        q = q.where(ViewingHistory.watched_at >= from_)
    if to:
        q = q.where(ViewingHistory.watched_at <= to)
    rows = list(db.scalars(q.order_by(ViewingHistory.watched_at.desc()).limit(limit)))
    out = []
    for r in rows:
        title = None
        if r.item_type == "episode":
            ep = db.get(Episode, r.item_id)
            if ep:
                show = db.get(Show, ep.show_id)
                title = f"{show.title} S{ep.season_number}E{ep.episode_number or 0}"
        elif r.item_type == "youtube_video":
            v = db.get(YouTubeVideo, r.item_id)
            title = v.title if v else None
        out.append(HistoryOut(id=r.id, item_type=r.item_type, item_id=r.item_id, status=r.status, source=r.source,
                              watched_at=r.watched_at, platform=r.platform, title=title))
    return out


@router.post("/history/mark", status_code=204)
def mark(body: HistoryMark, profile: Profile = Depends(get_profile), device: Device = Depends(get_device),
         db: Session = Depends(get_db)) -> None:
    if body.item_type == "youtube_video":
        if db.get(YouTubeVideo, body.item_id) is None:
            raise ApiError(404, "not_found", "Video not found")
        if body.status == "unwatched":
            lib.clear(db, profile.id, body.item_id)
        else:
            lib.record(db, profile, body.item_id, body.status, "user_confirmed", device, item_type="youtube_video")
        db.flush()
        engine.regenerate_profile(db, profile.id)
        db.commit()
        return
    ep = _episode(db, body.item_id)
    if body.status == "unwatched":
        lib.clear(db, profile.id, ep.id)
    else:
        lib.record(db, profile, ep.id, body.status, "user_confirmed", device)
        db.flush()
        advance_channels_for(db, profile.id, ep)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()


@router.post("/history/mark-up-to", status_code=204)
def mark_up_to(body: HistoryMarkShowUpTo, profile: Profile = Depends(get_profile), device: Device = Depends(get_device),
               db: Session = Depends(get_db)) -> None:
    """'I've already seen up to here': marks this and all earlier episodes watched."""
    ep = _episode(db, body.episode_id)
    eps = lib.ordered_episodes(db, ep.show_id)
    if ep not in eps:
        raise ApiError(422, "validation_error", "Specials can't be used for mark-up-to")
    already = lib.watched_ids(db, profile.id, [e.id for e in eps])
    for e in eps[: eps.index(ep) + 1]:
        if e.id not in already:
            lib.record(db, profile, e.id, "completed", "user_confirmed", device)
    db.flush()
    advance_channels_for(db, profile.id, ep)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()
