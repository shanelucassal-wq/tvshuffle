"""YouTube: account connection, followed channels, upload discovery and the YouTube queue."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_device, get_profile
from app.errors import ApiError
from app.models import Channel, ChannelItem, Device, Profile, YouTubeChannel, YouTubeFollow, YouTubeVideo
from app.schemas import (
    YouTubeChannelOut,
    YouTubeFollowIn,
    YouTubeFollowOut,
    YouTubeFollowUpdate,
    YouTubeProgress,
    YouTubeRefreshOut,
    YouTubeSignInPoll,
    YouTubeSignInStart,
    YouTubeStatus,
    YouTubeVideoOut,
)
from app.security import as_utc
from app.services import engine
from app.services import library as lib
from app.services import youtube as yt

router = APIRouter(prefix="/youtube", tags=["youtube"])
QUOTA_NOTE = ("Uses YouTube's free daily allowance (10,000 units). Checking one channel for new videos costs about 2 units. "
              "YouTube doesn't share your watch history with other apps, so TVShuffle only knows what you watch in TVShuffle.")


def _chan_out(ch: YouTubeChannel, followed: bool) -> YouTubeChannelOut:
    return YouTubeChannelOut(id=ch.id, youtube_id=ch.youtube_id, title=ch.title, thumbnail_url=ch.thumbnail_url, followed=followed)


def _follow_out(db: Session, f: YouTubeFollow, done: set[str]) -> YouTubeFollowOut:
    return YouTubeFollowOut(
        id=f.id, channel=_chan_out(f.channel, True), sort_order=f.sort_order, exclude_shorts=f.exclude_shorts,
        max_videos=f.max_videos, active=f.active, priority=f.priority,
        last_checked=as_utc(f.channel.last_checked_at) if f.channel.last_checked_at else None,
        queued=len(yt.channel_queue(db, f.profile_id, f.channel_id, done, f)),
    )


def _video_out(v: YouTubeVideo, ch: YouTubeChannel, status: str = "unwatched") -> YouTubeVideoOut:
    return YouTubeVideoOut(
        id=v.id, youtube_id=v.youtube_id, title=v.title, channel_id=ch.id, channel=ch.title,
        published_at=as_utc(v.published_at), duration_seconds=v.duration_seconds, is_short=v.is_short,
        thumbnail_url=v.thumbnail_url, status=status,
    )


def _get_follow(db: Session, profile: Profile, follow_id: str) -> YouTubeFollow:
    f = db.get(YouTubeFollow, follow_id)
    if f is None or f.profile_id != profile.id:
        raise ApiError(404, "not_found", "Followed channel not found")
    return f


@router.get("/status", response_model=YouTubeStatus)
def status(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> YouTubeStatus:
    fs = yt.follows(db, profile.id)
    checks = [as_utc(f.channel.last_checked_at) for f in fs if f.channel.last_checked_at]
    return YouTubeStatus(configured=yt.client_config(db) is not None, connected=yt.account(db, profile.id) is not None,
                         follows=len(fs), last_checked=max(checks) if checks else None, quota_note=QUOTA_NOTE)


@router.post("/sign-in", response_model=YouTubeSignInStart)
def sign_in_start(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> YouTubeSignInStart:
    """Starts Google's TV sign-in: show user_code and verification_url on screen, then poll."""
    return YouTubeSignInStart(**yt.start_sign_in(db, profile.id))


@router.post("/sign-in/poll", response_model=YouTubeSignInPoll)
def sign_in_poll(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> YouTubeSignInPoll:
    return YouTubeSignInPoll(status=yt.poll_sign_in(db, profile.id))


@router.post("/disconnect", status_code=204)
def disconnect(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> None:
    yt.disconnect(db, profile.id)


@router.get("/subscriptions", response_model=list[YouTubeChannelOut])
def subscriptions(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[YouTubeChannelOut]:
    """Channels the YouTube account subscribes to, marked if already followed in TVShuffle."""
    chans = yt.subscriptions(db, profile.id)
    followed = {f.channel_id for f in yt.follows(db, profile.id)}
    return [_chan_out(c, c.id in followed) for c in chans]


@router.get("/follows", response_model=list[YouTubeFollowOut])
def list_follows(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[YouTubeFollowOut]:
    done = yt.done_video_ids(db, profile.id)
    return [_follow_out(db, f, done) for f in yt.follows(db, profile.id)]


@router.post("/follows", response_model=YouTubeFollowOut, status_code=201)
def add_follow(body: YouTubeFollowIn, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> YouTubeFollowOut:
    if not body.youtube_id and not body.handle:
        raise ApiError(422, "validation_error", "Give a channel id or a handle")
    ch = yt.lookup_channel(db, profile.id, youtube_id=body.youtube_id, handle=body.handle)
    f = yt.follow(db, profile.id, ch)
    db.commit()
    yt.refresh_channel(db, profile.id, ch)
    engine.regenerate_profile(db, profile.id)
    db.commit()
    return _follow_out(db, f, yt.done_video_ids(db, profile.id))


@router.patch("/follows/{follow_id}", response_model=YouTubeFollowOut)
def update_follow(follow_id: str, body: YouTubeFollowUpdate, profile: Profile = Depends(get_profile),
                  db: Session = Depends(get_db)) -> YouTubeFollowOut:
    f = _get_follow(db, profile, follow_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(f, k, v)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()
    return _follow_out(db, f, yt.done_video_ids(db, profile.id))


@router.delete("/follows/{follow_id}", status_code=204)
def remove_follow(follow_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> None:
    """Stop following. The channel also leaves any TVShuffle channel it was part of."""
    f = _get_follow(db, profile, follow_id)
    for item in db.scalars(select(ChannelItem).join(Channel).where(
            Channel.profile_id == profile.id, ChannelItem.source_type == "youtube_channel",
            ChannelItem.source_id == f.channel_id)):
        db.delete(item)
    db.delete(f)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()


@router.post("/refresh", response_model=YouTubeRefreshOut)
def refresh(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> YouTubeRefreshOut:
    """Check every followed channel for new uploads now."""
    new = yt.refresh_profile(db, profile.id, force=True)
    engine.regenerate_profile(db, profile.id)
    db.commit()
    return YouTubeRefreshOut(new_videos=new)


@router.get("/queue", response_model=list[YouTubeVideoOut])
def get_queue(mode: str = Query("rotate", pattern="^(rotate|newest|priority)$"), limit: int = Query(50, ge=1, le=200),
              profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[YouTubeVideoOut]:
    """Unwatched videos from followed channels, in play order."""
    entries = yt.queue(db, profile.id, mode, limit)
    statuses = lib.status_map(db, profile.id, [e.video.id for e in entries])
    return [_video_out(e.video, e.channel, statuses.get(e.video.id, "unwatched")) for e in entries]


@router.post("/videos/{video_id}/progress", status_code=204)
def progress(video_id: str, body: YouTubeProgress, profile: Profile = Depends(get_profile),
             device: Device = Depends(get_device), db: Session = Depends(get_db)) -> None:
    """Reported by TVShuffle's player (started / completed) or by the user (skipped = leave out of my queue)."""
    v = db.get(YouTubeVideo, video_id)
    if v is None:
        raise ApiError(404, "not_found", "Video not found")
    if body.status == "unwatched":
        lib.clear(db, profile.id, v.id)
    else:
        source = "user_confirmed" if body.status == "skipped" else "player_reported"
        lib.record(db, profile, v.id, body.status, source, device, item_type="youtube_video")
    db.flush()
    if body.status != "started":
        engine.regenerate_profile(db, profile.id)
    db.commit()
