"""Shared response builders for slots and channels."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Channel, ChannelItem, Episode, Franchise, LibraryEntry, Provider, Schedule, ScheduleItem, Show, YouTubeChannel, YouTubeVideo
from app.schemas import ChannelItemOut, ChannelOut, EpisodeBrief, ScheduleOut, Slot, SlotItem
from app.security import as_utc
from app.services import engine


class SlotBuilder:
    def __init__(self, db: Session, profile_id: str):
        self.db, self.profile_id = db, profile_id
        self._channels: dict[str, Channel] = {}
        self._sched: dict[str, Schedule] = {}
        self._prov: dict[str, Provider | None] = {}

    def provider_for_show(self, show_id: str) -> Provider | None:
        if show_id not in self._prov:
            e = self.db.scalar(select(LibraryEntry).where(LibraryEntry.profile_id == self.profile_id, LibraryEntry.show_id == show_id))
            self._prov[show_id] = e.preferred_provider if e else None
        return self._prov[show_id]

    def __call__(self, s: ScheduleItem) -> Slot:
        sch = self._sched.get(s.schedule_id) or self.db.get(Schedule, s.schedule_id)
        self._sched[s.schedule_id] = sch
        ch = self._channels.get(sch.channel_id) or self.db.get(Channel, sch.channel_id)
        self._channels[sch.channel_id] = ch
        base = dict(id=s.id, channel_id=ch.id, channel=ch.name, schedule_id=sch.id,
                    starts_at=as_utc(s.starts_at), ends_at_estimated=as_utc(s.ends_at_estimated),
                    state=s.state, generation=s.generation, anytime=sch.kind == "anytime",
                    binge=bool((ch.rotation_params_json or {}).get("binge")))
        if s.item_type == "youtube_video":
            v = self.db.get(YouTubeVideo, s.item_id)
            ytc = self.db.get(YouTubeChannel, v.channel_id)
            return Slot(**base, item=SlotItem(
                type="youtube_video", id=v.id, show_id=ytc.id, show=ytc.title, season=None, episode=None, title=v.title,
                runtime_minutes=v.runtime_minutes, provider="youtube", provider_name="YouTube",
                youtube_video_id=v.youtube_id, thumbnail_url=v.thumbnail_url))
        ep = self.db.get(Episode, s.item_id)
        show = self.db.get(Show, ep.show_id)
        prov = self.provider_for_show(show.id)
        return Slot(
            id=s.id, channel_id=ch.id, channel=ch.name, schedule_id=sch.id,
            starts_at=as_utc(s.starts_at), ends_at_estimated=as_utc(s.ends_at_estimated),
            item=SlotItem(type="episode", id=ep.id, show_id=show.id, show=show.title, season=ep.season_number,
                          episode=ep.episode_number, title=ep.title, runtime_minutes=ep.runtime_minutes,
                          provider=prov.slug if prov else None, provider_name=prov.name if prov else None,
                          thumbnail_url=ep.image_url or show.backdrop_url or None, poster_url=show.poster_url,
                          backdrop_url=show.backdrop_url or None),
            state=s.state, generation=s.generation, anytime=sch.kind == "anytime",
            binge=bool((ch.rotation_params_json or {}).get("binge")),
        )


def slots_for_profile(db: Session, profile_id: str, start: datetime | None = None, end: datetime | None = None,
                      states: tuple[str, ...] | None = None) -> list[ScheduleItem]:
    channels = list(db.scalars(select(Channel).where(Channel.profile_id == profile_id)))
    for ch in channels:
        engine.ensure_fresh(db, ch)
    db.commit()
    sched_ids = [s.id for ch in channels for s in ch.schedules]
    if not sched_ids:
        return []
    q = select(ScheduleItem).where(ScheduleItem.schedule_id.in_(sched_ids))
    if start is not None:
        q = q.where(ScheduleItem.ends_at_estimated > start)
    if end is not None:
        q = q.where(ScheduleItem.starts_at < end)
    if states:
        q = q.where(ScheduleItem.state.in_(states))
    return list(db.scalars(q.order_by(ScheduleItem.starts_at)))


def schedule_out(s: Schedule) -> ScheduleOut:
    return ScheduleOut(
        id=s.id, channel_id=s.channel_id, kind=s.kind, start_time_local=s.start_time_local, days_of_week=s.days_of_week,
        block_duration_minutes=s.block_duration_minutes, transition_seconds=s.transition_seconds,
        paused_from=s.paused_from, paused_until=s.paused_until,
    )


def item_out(db: Session, item: ChannelItem, profile_id: str) -> ChannelItemOut:
    if engine.is_youtube(item):
        ytc = db.get(YouTubeChannel, item.source_id)
        q = engine.item_episodes(db, item, profile_id)
        return ChannelItemOut(
            id=item.id, position=item.position, source_type=item.source_type, source_id=item.source_id,
            title=f"{ytc.title} (YouTube)" if ytc else "(removed YouTube channel)", chronology_mode=item.chronology_mode,
            weight=item.weight, block_size=item.block_size, status=item.status, skip_watched=True,
            next_episode=None, finished=not q, next_video_title=q[0].title if q else None,
            image_url=getattr(ytc, "thumbnail_url", None) if ytc else None,
        )
    if engine.is_franchise(item):
        f = db.get(Franchise, item.source_id)
        title = f"{f.name} (franchise)" if f else "(removed franchise)"
        first = db.get(Show, sorted(f.members, key=lambda m: m.created_at)[0].show_id) if f and f.members else None
        image = first.poster_url if first else None
    else:
        show = db.get(Show, item.source_id)
        title = show.title if show else "(removed show)"
        image = show.poster_url if show else None
    cur = engine.ensure_cursor(db, item, profile_id)
    eps = engine.item_episodes(db, item, profile_id)
    nxt = None
    if not cur.finished and cur.next_episode_id:
        e = db.get(Episode, cur.next_episode_id)
        if e:
            other = db.get(Show, e.show_id) if e.show_id != item.source_id else None
            nxt = EpisodeBrief(id=e.id, season=e.season_number, episode=e.episode_number, title=e.title,
                               runtime_minutes=e.runtime_minutes, is_special=e.is_special,
                               show=other.title if other else None, image_url=e.image_url)
    return ChannelItemOut(
        id=item.id, position=item.position, source_type=item.source_type, source_id=item.source_id,
        title=title, chronology_mode=item.chronology_mode, weight=item.weight,
        block_size=item.block_size, status=item.status, skip_watched=engine.skip_watched(item),
        next_episode=nxt, finished=cur.finished or not eps, image_url=image,
    )


def next_start(db: Session, ch: Channel) -> datetime | None:
    ids = [s.id for s in ch.schedules]
    if not ids:
        return None
    s = db.scalar(select(ScheduleItem).where(ScheduleItem.schedule_id.in_(ids), ScheduleItem.state == "planned",
                                              ScheduleItem.starts_at >= utcnow()).order_by(ScheduleItem.starts_at))
    return as_utc(s.starts_at) if s else None


def channel_out(db: Session, ch: Channel) -> ChannelOut:
    return ChannelOut(
        id=ch.id, name=ch.name, description=ch.description, rotation_rule=ch.rotation_rule, status=ch.status,
        items=[item_out(db, i, ch.profile_id) for i in ch.items], schedules=[schedule_out(s) for s in ch.schedules],
        next_start=next_start(db, ch),
    )
