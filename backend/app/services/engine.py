"""The programming engine: cursors, rotation, schedule materialization and recalculation.

Rules (docs/ARCHITECTURE.md §4):
* Each channel item has a cursor: the next episode of its show. Shows advance independently.
* A channel's schedules define blocks (e.g. every night at 20:00). Each block pulls episodes from the
  channel items according to the rotation rule and lays them back to back using episode runtimes.
* Slots in blocks that have started are kept, so tonight's lineup doesn't shift under you. Future blocks
  are disposable: they are regenerated deterministically from cursors whenever something changes.
* Missed blocks (ended, never watched) are dropped, and their episodes come up again next time.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Channel, ChannelItem, Cursor, Episode, LibraryEntry, Profile, Schedule, ScheduleItem
from app.security import as_utc
from app.services.library import ordered_episodes, watched_ids

WINDOW_DAYS = 7
DEFAULT_RUNTIME = 30
MAX_SLOTS_PER_BLOCK = 200
STALE_AFTER = timedelta(minutes=15)


def _tz(profile: Profile) -> ZoneInfo:
    try:
        return ZoneInfo(profile.timezone)
    except Exception:  # noqa: BLE001 - unknown zone names fall back safely
        return ZoneInfo("America/New_York")


def _include_specials(db: Session, item: ChannelItem, profile_id: str) -> bool:
    if item.source_type != "show":
        return False
    if (item.progression_rule_json or {}).get("include_specials") is not None:
        return bool(item.progression_rule_json["include_specials"])
    entry = db.scalar(
        select(LibraryEntry).where(LibraryEntry.profile_id == profile_id, LibraryEntry.show_id == item.source_id)
    )
    return bool(entry and entry.include_specials)


def is_youtube(item: ChannelItem) -> bool:
    return item.source_type == "youtube_channel"


def is_franchise(item: ChannelItem) -> bool:
    return item.source_type == "franchise"


def item_episodes(db: Session, item: ChannelItem, profile_id: str) -> list:
    """The ordered things this channel item plays: episodes of a show, or a YouTube channel's queue.
    A YouTube queue already leaves out watched and skipped videos, so it always starts at the front."""
    if is_youtube(item):
        from app.services.youtube import channel_queue  # local import: youtube imports models only

        return channel_queue(db, profile_id, item.source_id)
    from app.services import chronology  # local import: chronology imports library only

    if is_franchise(item):
        return [pl.episode for pl in chronology.franchise_order(db, item.source_id, item.chronology_mode)]
    # Without crossovers, a story ordering or corrections this is exactly the broadcast order (ordered_episodes).
    return chronology.show_order(db, item.source_id, _include_specials(db, item, profile_id), item.chronology_mode,
                                 include_crossovers=(item.progression_rule_json or {}).get("include_crossovers", True))


def skip_watched(item: ChannelItem) -> bool:
    return (item.progression_rule_json or {}).get("skip_watched", True)


def ensure_cursor(db: Session, item: ChannelItem, profile_id: str) -> Cursor:
    if item.cursor is None and is_youtube(item):
        item.cursor = Cursor(profile_id=profile_id, channel_item_id=item.id, next_episode_id=None, finished=False)
        db.flush()
    if item.cursor is None:
        eps = item_episodes(db, item, profile_id)
        item.cursor = Cursor(profile_id=profile_id, channel_item_id=item.id,
                             next_episode_id=eps[0].id if eps else None, finished=not eps)
        db.flush()
    return item.cursor


def cursor_index(eps: list[Episode], cursor: Cursor) -> int:
    if cursor.finished:
        return len(eps)
    if cursor.next_episode_id is None:
        return 0
    for i, e in enumerate(eps):
        if e.id == cursor.next_episode_id:
            return i
    return 0  # episode no longer in the ordering (e.g. specials toggled off): start over safely


def set_cursor_index(cursor: Cursor, eps: list[Episode], index: int) -> None:
    if index >= len(eps):
        cursor.finished, cursor.next_episode_id = True, None
    else:
        cursor.finished, cursor.next_episode_id = False, eps[max(index, 0)].id


def advance_past(db: Session, item: ChannelItem, profile_id: str, episode_id: str) -> None:
    """After an episode is completed or skipped, move the cursor past it (never backwards)."""
    if is_youtube(item):
        return  # watched/skipped videos drop out of the queue by themselves
    cursor = ensure_cursor(db, item, profile_id)
    eps = item_episodes(db, item, profile_id)
    ids = [e.id for e in eps]
    if episode_id not in ids:
        return
    set_cursor_index(cursor, eps, max(cursor_index(eps, cursor), ids.index(episode_id) + 1))


@dataclass
class _Seq:
    eps: list  # Episode or YouTubeVideo: anything with .id and .runtime_minutes
    idx: int
    watched: set[str] = field(default_factory=set)

    def consume(self, episode_id: str) -> None:
        for i, e in enumerate(self.eps):
            if e.id == episode_id:
                self.idx = max(self.idx, i + 1)
                return

    def take(self) -> Episode | None:
        while self.idx < len(self.eps) and self.eps[self.idx].id in self.watched:
            self.idx += 1
        if self.idx >= len(self.eps):
            return None
        ep = self.eps[self.idx]
        self.idx += 1
        return ep


def _block_starts(schedule: Schedule, tz: ZoneInfo, first_day: date, days: int) -> list[tuple[datetime, int | None]]:
    """(block start in UTC, block length limit in minutes) for each scheduled day in the window."""
    hh, mm = (int(x) for x in schedule.start_time_local.split(":"))
    out = []
    for d in range(days):
        day = first_day + timedelta(days=d)
        if not schedule.days_of_week & (1 << day.weekday()):
            continue
        start = datetime.combine(day, time(hh, mm), tzinfo=tz).astimezone(ZoneInfo("UTC"))
        if schedule.paused_from and as_utc(schedule.paused_from) <= start and (
            schedule.paused_until is None or start < as_utc(schedule.paused_until)
        ):
            continue
        limit = 24 * 60 if schedule.kind == "continuous" else schedule.block_duration_minutes
        out.append((start, limit))
    return out


def regenerate_channel(db: Session, channel: Channel, now: datetime | None = None, days: int = WINDOW_DAYS,
                       replan_running: bool = False) -> None:
    """Rebuild the lineup. With replan_running (the user just reordered the channel), the not-yet-started
    programs of the block running right now are rebuilt in the new order too; what was watched, skipped or
    is playing stays put."""
    now = now or utcnow()
    profile = db.get(Profile, channel.profile_id)
    tz = _tz(profile)
    schedules = list(channel.schedules)
    sched_ids = [s.id for s in schedules]

    existing = list(db.scalars(select(ScheduleItem).where(ScheduleItem.schedule_id.in_(sched_ids)))) if sched_ids else []
    # Group by block to decide what to keep.
    by_sched = {s.id: s for s in schedules}
    blocks: dict[tuple[str, datetime], list[ScheduleItem]] = {}
    for s in existing:
        blocks.setdefault((s.schedule_id, as_utc(s.block_start)), []).append(s)
    keep_block_keys = set()
    replan: dict[tuple[str, datetime], list[ScheduleItem]] = {}  # running block -> slots that stay
    pending_kept: list[ScheduleItem] = []
    for key, slots in blocks.items():
        block_start = key[1]
        block_end = max(as_utc(s.ends_at_estimated) for s in slots)
        started = block_start <= now
        if by_sched[key[0]].kind == "anytime":
            continue  # no clock: the lineup is rebuilt from now every time (see below)
        if started and block_end > now:
            keep_block_keys.add(key)  # the block running right now stays as planned
            if replan_running:
                stay = sorted((s for s in slots if s.state != "planned"), key=lambda s: as_utc(s.starts_at))
                replan[key] = stay
                pending_kept += [s for s in stay if s.state == "playing"]
            else:
                pending_kept += [s for s in slots if s.state in ("planned", "playing")]
    for key, slots in blocks.items():
        for s in slots:
            if key in keep_block_keys:
                if key in replan and s.state == "planned":
                    db.delete(s)
                continue
            if s.state in ("completed", "skipped") and key[1] <= now:
                continue  # history of blocks that have started stays; future blocks are rebuilt (history has the record)
            if s.state == "playing" and as_utc(s.block_start) <= now:
                if by_sched[key[0]].kind == "anytime":
                    pending_kept.append(s)
                continue  # never delete a slot someone is watching
            db.delete(s)
    db.flush()

    items = [i for i in channel.items if i.status == "active"] if channel.status == "active" else []
    seqs: dict[str, _Seq] = {}
    for item in items:
        eps = item_episodes(db, item, channel.profile_id)
        cur = ensure_cursor(db, item, channel.profile_id)
        w = watched_ids(db, channel.profile_id, [e.id for e in eps]) if skip_watched(item) else set()
        seqs[item.id] = _Seq(eps, 0 if is_youtube(item) else cursor_index(eps, cur), w)
    for s in pending_kept:
        if s.channel_item_id in seqs:
            seqs[s.channel_item_id].consume(s.item_id)

    today = now.astimezone(tz).date()
    planned: list[tuple[datetime, int | None, Schedule]] = []
    for sch in schedules:
        if sch.kind == "anytime":
            # No set time: one lineup starting now (after anything playing), in order, rebuilt whenever it's
            # regenerated, so nothing is ever "missed" because of the clock.
            playing_end = max((as_utc(s.ends_at_estimated) for s in pending_kept if s.schedule_id == sch.id), default=None)
            start = max(now, playing_end) if playing_end else now
            if not sch.paused_from or as_utc(sch.paused_from) > now or (sch.paused_until and as_utc(sch.paused_until) <= now):
                planned.append((start.replace(second=0, microsecond=0), 24 * 60, sch))
            continue
        for start, limit in _block_starts(sch, tz, today - timedelta(days=1), days + 1):
            if (sch.id, start) in keep_block_keys:
                continue
            planned.append((start, limit, sch))
    planned.sort(key=lambda p: p[0])

    for sch in schedules:
        sch.generation += 1
        sch.last_generated_at = now

    by_id = {sch.id: sch for sch in schedules}
    for (sch_id, block_start), stay in replan.items():
        sch = by_id[sch_id]
        limit = 24 * 60 if sch.kind == "continuous" else sch.block_duration_minutes
        gap = timedelta(seconds=sch.transition_seconds)
        start = as_utc(stay[-1].ends_at_estimated) + gap if stay else block_start
        if limit is not None:
            remaining = int((block_start + timedelta(minutes=limit) - start).total_seconds() // 60)
            if remaining <= 0:
                continue
            order = items
        else:
            remaining = None
            done = {s.channel_item_id for s in stay}
            order = [i for i in items if i.id not in done]  # one pass per night: don't repeat a show
        for item, ep, s_at, e_at in _build_block(channel, order, seqs, start, remaining, sch):
            db.add(ScheduleItem(
                schedule_id=sch.id, channel_item_id=item.id, block_start=block_start, starts_at=s_at,
                ends_at_estimated=e_at, item_type="youtube_video" if is_youtube(item) else "episode", item_id=ep.id,
                state="planned", generation=sch.generation,
            ))
    for start, limit, sch in planned:
        slots = _build_block(channel, _anytime_rotation(items, existing, sch) if sch.kind == "anytime" else items,
                             seqs, start, limit, sch)
        if not slots:
            continue
        if slots[-1][2] <= now:
            # Block already over (e.g. last night): undo what it consumed so those episodes come up next time.
            for item, ep, _, _ in reversed(slots):
                seqs[item.id].idx = min(seqs[item.id].idx, seqs[item.id].eps.index(ep))
            continue
        for item, ep, s_at, e_at in slots:
            db.add(ScheduleItem(
                schedule_id=sch.id, channel_item_id=item.id, block_start=start, starts_at=s_at,
                ends_at_estimated=e_at, item_type="youtube_video" if is_youtube(item) else "episode", item_id=ep.id, state="planned",
                generation=sch.generation,
            ))
    db.flush()


def _anytime_rotation(items: list[ChannelItem], existing: list[ScheduleItem], sch: Schedule) -> list[ChannelItem]:
    """An anytime lineup carries on the rotation: it starts with the show after the last one played."""
    played = [s for s in existing if s.schedule_id == sch.id and s.state in ("completed", "skipped", "playing")]
    if not played or not items:
        return items
    last = max(played, key=lambda s: as_utc(s.starts_at)).channel_item_id
    ids = [i.id for i in items]
    if last not in ids:
        return items
    k = ids.index(last) + 1
    return items[k:] + items[:k]


def _build_block(channel, items, seqs, start, limit, sch):
    slots = []
    t = start
    end = start + timedelta(minutes=limit) if limit else None
    rule = channel.rotation_rule
    gap = timedelta(seconds=sch.transition_seconds)
    while True:
        progressed = False
        for item in items:
            count = item.block_size if rule == "block" else (item.weight if rule == "round_robin" else 1)
            for _ in range(max(count, 1)):
                seq = seqs[item.id]
                save = seq.idx
                ep = seq.take()
                if ep is None:
                    break
                runtime = timedelta(minutes=ep.runtime_minutes or DEFAULT_RUNTIME)
                if end is not None and t + runtime > end and slots:
                    seq.idx = save
                    return slots
                slots.append((item, ep, t, t + runtime))
                t += runtime + gap
                progressed = True
                if len(slots) >= MAX_SLOTS_PER_BLOCK:
                    return slots
        if end is None or not progressed:
            return slots


def ensure_fresh(db: Session, channel: Channel, now: datetime | None = None) -> None:
    """Regenerate lazily when the lineup is older than STALE_AFTER (e.g. a new day has started)."""
    now = now or utcnow()
    stale = any(
        s.last_generated_at is None or now - as_utc(s.last_generated_at) > STALE_AFTER for s in channel.schedules
    )
    if stale:
        regenerate_channel(db, channel, now)


def regenerate_profile(db: Session, profile_id: str, now: datetime | None = None) -> None:
    for ch in db.scalars(select(Channel).where(Channel.profile_id == profile_id)):
        regenerate_channel(db, ch, now)


def clear_future(db: Session, schedule: Schedule) -> None:
    db.execute(delete(ScheduleItem).where(ScheduleItem.schedule_id == schedule.id, ScheduleItem.state == "planned"))
