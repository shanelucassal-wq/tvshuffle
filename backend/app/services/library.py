"""Episode ordering and watched state."""

from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Device, Episode, Profile, ViewingHistory

_FAR = date(9999, 12, 31)


def ordered_episodes(db: Session, show_id: str, include_specials: bool = False) -> list[Episode]:
    """Broadcast order: season, then episode number; specials (if included) by air date within their season.
    Season 0 (a common place for specials) sorts last."""
    eps = list(db.scalars(select(Episode).where(Episode.show_id == show_id)))
    if not include_specials:
        eps = [e for e in eps if not e.is_special and e.season_number > 0]
    return sorted(
        eps,
        key=lambda e: (
            e.season_number if e.season_number > 0 else 10_000,
            e.episode_number if e.episode_number is not None else 10_000,
            e.original_air_date or _FAR,
        ),
    )


def watched_ids(db: Session, profile_id: str, item_ids: list[str] | None = None) -> set[str]:
    q = select(ViewingHistory.item_id).where(
        ViewingHistory.profile_id == profile_id, ViewingHistory.status == "completed"
    )
    if item_ids is not None:
        q = q.where(ViewingHistory.item_id.in_(item_ids))
    return set(db.scalars(q))


def status_map(db: Session, profile_id: str, item_ids: list[str]) -> dict[str, str]:
    """Latest status per item: completed beats skipped beats in_progress/started."""
    rank = {"completed": 3, "skipped": 2, "in_progress": 1, "started": 0}
    out: dict[str, str] = {}
    rows = db.scalars(
        select(ViewingHistory).where(ViewingHistory.profile_id == profile_id, ViewingHistory.item_id.in_(item_ids))
    )
    for r in rows:
        if r.item_id not in out or rank[r.status] > rank[out[r.item_id]]:
            out[r.item_id] = r.status
    return out


def record(
    db: Session,
    profile: Profile,
    item_id: str,
    status: str,
    source: str,
    device: Device | None = None,
    channel_id: str | None = None,
    schedule_item_id: str | None = None,
    item_type: str = "episode",
) -> ViewingHistory:
    row = ViewingHistory(
        profile_id=profile.id, item_type=item_type, item_id=item_id, status=status, source=source,
        watched_at=utcnow(), device_id=device.id if device else None,
        platform=device.platform if device else None, channel_id=channel_id, schedule_item_id=schedule_item_id,
    )
    db.add(row)
    return row


def clear(db: Session, profile_id: str, item_id: str) -> None:
    """Mark unwatched: removes completed/skipped records for the item."""
    db.execute(
        delete(ViewingHistory).where(
            ViewingHistory.profile_id == profile_id,
            ViewingHistory.item_id == item_id,
            ViewingHistory.status.in_(("completed", "skipped")),
        )
    )
