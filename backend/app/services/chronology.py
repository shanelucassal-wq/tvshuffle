"""Franchise chronology engine (Phase 4). Reusable and data-driven: nothing here knows any particular show.

Order for a franchise, built in four layers:
1. Air order: every member show's regular episodes merged by broadcast timestamp (TVmaze airstamp). Same-night
   crossovers that air back to back come out in the right order by themselves. Confidence: "confirmed" when the
   timestamp is known, "estimated" when only the date (or nothing) is known.
2. Crossover events: all parts of an event are kept together, in part order, where the first part falls.
3. Story order (optional): an ordering the owner imported; listed episodes are re-ordered among the places
   listed episodes hold, taking its confidence; unlisted episodes keep their places.
4. Corrections the owner made, applied in the order they were made.

Season and episode numbers alone are never treated as proof of chronology across shows.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import (
    ChronologyCorrection,
    CrossoverEvent,
    CrossoverPart,
    Episode,
    Franchise,
    FranchiseMembership,
    Ordering,
    OrderingEntry,
    Show,
)
from app.security import as_utc
from app.services.library import ordered_episodes

_FAR = datetime(9999, 1, 1)


@dataclass
class Placed:
    episode: Episode
    confidence: str
    note: str | None = None
    crossover: str | None = None  # name of the crossover event the episode is part of


# ---------- building blocks ----------
def _air_key(e: Episode, show_rank: int, idx: int):
    if e.airstamp is not None:
        stamp = as_utc(e.airstamp).replace(tzinfo=None)
    elif e.original_air_date is not None:
        stamp = datetime.combine(e.original_air_date, datetime.min.time()) + timedelta(hours=23, minutes=59)
    else:
        stamp = _FAR
    return (stamp, show_rank, idx)


def air_order(db: Session, show_ids: list[str]) -> list[Placed]:
    rows = []
    for rank, sid in enumerate(show_ids):
        for idx, e in enumerate(ordered_episodes(db, sid)):
            conf = "confirmed" if e.airstamp else "estimated"
            note = None if e.airstamp else ("aired on this date; time unknown" if e.original_air_date else "no air date known")
            rows.append((_air_key(e, rank, idx), Placed(e, conf, note)))
    return [p for _, p in sorted(rows, key=lambda r: r[0])]


def events_for(db: Session, episode_ids: set[str]) -> list[CrossoverEvent]:
    if not episode_ids:
        return []
    ev_ids = set(db.scalars(select(CrossoverPart.crossover_event_id).where(CrossoverPart.episode_id.in_(episode_ids))))
    return list(db.scalars(select(CrossoverEvent).where(CrossoverEvent.id.in_(ev_ids)))) if ev_ids else []


def keep_crossovers_together(order: list[Placed], events: list[CrossoverEvent]) -> list[Placed]:
    for ev in events:
        part_ids = [p.episode_id for p in ev.parts]
        present = [i for i, pl in enumerate(order) if pl.episode.id in part_ids]
        if len(present) < 2:
            for i in present:
                order[i].crossover = ev.name
            continue
        by_id = {order[i].episode.id: order[i] for i in present}
        first = present[0]
        rest = [pl for i, pl in enumerate(order) if i not in present]
        block = [by_id[pid] for pid in part_ids if pid in by_id]
        for pl in block:
            pl.crossover = ev.name
            if ev.confidence != "confirmed" and pl.confidence == "confirmed":
                pl.confidence = ev.confidence
        insert_at = sum(1 for i in range(first) if i not in present)
        order = rest[:insert_at] + block + rest[insert_at:]
    return order


def apply_story(order: list[Placed], ordering: Ordering | None) -> list[Placed]:
    if ordering is None or not ordering.entries:
        return order
    entry = {e.episode_id: e for e in ordering.entries}
    listed = sorted((pl for pl in order if pl.episode.id in entry), key=lambda pl: entry[pl.episode.id].position)
    for pl in listed:
        pl.confidence, pl.note = entry[pl.episode.id].confidence, entry[pl.episode.id].note or ordering.source_description
    # Listed episodes fill the places listed episodes held, in story order; unlisted ones keep their places.
    it = iter(listed)
    return [next(it) if pl.episode.id in entry else pl for pl in order]


def apply_corrections(order: list[Placed], corrections: list[ChronologyCorrection]) -> list[Placed]:
    for c in corrections:
        idx = next((i for i, pl in enumerate(order) if pl.episode.id == c.episode_id), None)
        if idx is None:
            continue
        pl = order.pop(idx)
        pl.confidence, pl.note = "confirmed", (c.reason or "moved by you")
        if c.after_episode_id is None:
            order.insert(0, pl)
            continue
        at = next((i for i, x in enumerate(order) if x.episode.id == c.after_episode_id), None)
        order.insert(len(order) if at is None else at + 1, pl)
    return order


def _corrections(db: Session, scope_type: str, scope_id: str) -> list[ChronologyCorrection]:
    return list(db.scalars(select(ChronologyCorrection).where(
        ChronologyCorrection.scope_type == scope_type, ChronologyCorrection.scope_id == scope_id)
        .order_by(ChronologyCorrection.created_at)))


def story_ordering(db: Session, scope_type: str, scope_id: str) -> Ordering | None:
    return db.scalar(select(Ordering).where(Ordering.scope_type == scope_type, Ordering.scope_id == scope_id,
                                            Ordering.kind == "story"))


# ---------- the orders the engine plays ----------
def member_show_ids(f: Franchise) -> list[str]:
    return [m.show_id for m in f.members]


def franchise_order(db: Session, franchise_id: str, mode: str = "franchise") -> list[Placed]:
    """mode 'broadcast' / 'franchise': air order with crossovers together. 'story': plus the story ordering.
    Corrections apply to every mode."""
    f = db.get(Franchise, franchise_id)
    if f is None:
        return []
    order = air_order(db, member_show_ids(f))
    order = keep_crossovers_together(order, events_for(db, {pl.episode.id for pl in order}))
    if mode == "story":
        order = apply_story(order, story_ordering(db, "franchise", f.id))
    return apply_corrections(order, _corrections(db, "franchise", f.id))


def show_order(db: Session, show_id: str, include_specials: bool = False, mode: str = "broadcast",
               include_crossovers: bool = True) -> list[Episode]:
    """One show's episodes. Story mode uses the show's story ordering when there is one. Required crossover parts
    from other shows are pulled in (when their episodes are known), so a crossover isn't cut short."""
    eps = ordered_episodes(db, show_id, include_specials)
    order = [Placed(e, "confirmed") for e in eps]
    if mode == "story":
        order = apply_story(order, story_ordering(db, "show", show_id))
    order = apply_corrections(order, _corrections(db, "show", show_id))
    if not include_crossovers:
        return [pl.episode for pl in order]
    events = events_for(db, {e.id for e in eps})
    if not events:
        return [pl.episode for pl in order]
    own = {pl.episode.id for pl in order}
    out: list[Episode] = []
    seen: set[str] = set()
    for pl in order:
        if pl.episode.id in seen:
            continue
        ev = next((ev for ev in events if any(p.episode_id == pl.episode.id for p in ev.parts)), None)
        if ev is None:
            out.append(pl.episode)
            seen.add(pl.episode.id)
            continue
        # The whole event, in part order, where this show's first part falls.
        for part in ev.parts:
            e = db.get(Episode, part.episode_id)
            if e is None or e.id in seen:
                continue
            if (e.show_id == show_id and e.id in own) or (e.show_id != show_id and part.is_required):
                out.append(e)
                seen.add(e.id)
    return out


# ---------- tools for the owner ----------
def suggest_crossovers(db: Session, franchise_id: str, window_hours: int = 4) -> list[list[Episode]]:
    """Episodes of different member shows that aired back to back on the same night and aren't in an event yet.
    Only a suggestion: the owner confirms it on the admin page."""
    f = db.get(Franchise, franchise_id)
    if f is None:
        return []
    order = [pl.episode for pl in air_order(db, member_show_ids(f)) if pl.episode.airstamp]
    in_event = set(db.scalars(select(CrossoverPart.episode_id)))
    groups: list[list[Episode]] = []
    cur: list[Episode] = []
    for e in order:
        if cur and (as_utc(e.airstamp) - as_utc(cur[-1].airstamp) > timedelta(hours=window_hours / 2)
                    or as_utc(e.airstamp) - as_utc(cur[0].airstamp) > timedelta(hours=window_hours)):
            if len({x.show_id for x in cur}) > 1:
                groups.append(cur)
            cur = []
        cur.append(e)
    if len({x.show_id for x in cur}) > 1:
        groups.append(cur)
    # Only nights where shows met that are not already recorded. Most such nights are just a shared schedule,
    # which is why these are suggestions.
    return [g for g in groups if not all(e.id in in_event for e in g)]


def create_crossover(db: Session, name: str, episode_ids: list[str], franchise_id: str | None = None,
                     confidence: str = "likely", source_ref: str | None = None) -> CrossoverEvent:
    if len(episode_ids) < 2:
        raise ApiError(422, "validation_error", "A crossover needs at least two episodes")
    eps = [db.get(Episode, i) for i in episode_ids]
    if any(e is None for e in eps):
        raise ApiError(404, "not_found", "Episode not found")
    ev = CrossoverEvent(name=name.strip() or "Crossover", franchise_id=franchise_id, confidence=confidence, source_ref=source_ref)
    ev.parts = [CrossoverPart(episode_id=e.id, part_number=n + 1) for n, e in enumerate(eps)]
    db.add(ev)
    return ev


_LINE = re.compile(r"^\s*(?:(?P<show>.+?)\s+)?S(?P<s>\d{1,3})\s*E(?P<e>\d{1,4})\b(?P<rest>.*)$", re.I)


def match_lines(db: Session, shows: list[Show], text: str) -> tuple[list[Episode], list[str]]:
    """Episodes from lines like "Chicago Fire S03E10 (optional note)", or "S1E5" when there is one show.
    Returns the episodes in line order (each once) and the lines that matched nothing."""
    found, unmatched, used = [], [], set()
    for raw in text.splitlines():
        if not raw.strip():
            continue
        m = _LINE.match(raw)
        show = None
        if m:
            if m.group("show"):
                key = m.group("show").strip().lower()
                show = next((s for s in shows if s.title.lower() == key), None) or \
                    next((s for s in shows if key in s.title.lower()), None)
            elif len(shows) == 1:
                show = shows[0]
        ep = None
        if show is not None:
            ep = db.scalar(select(Episode).where(Episode.show_id == show.id, Episode.season_number == int(m.group("s")),
                                                 Episode.episode_number == int(m.group("e"))))
        if ep is None or ep.id in used:
            unmatched.append(raw.strip())
            continue
        used.add(ep.id)
        found.append(ep)
    return found, unmatched


def import_story(db: Session, scope_type: str, scope_id: str, text: str, source: str | None,
                 confidence: str = "likely") -> tuple[Ordering, list[str]]:
    """Story order from pasted lines like "Chicago Fire S03E10" (franchise) or "S1E5" (one show).
    Returns the ordering and the lines it couldn't match. Replaces any earlier story ordering for the scope."""
    if scope_type == "franchise":
        f = db.get(Franchise, scope_id)
        if f is None:
            raise ApiError(404, "not_found", "Franchise not found")
        shows = [db.get(Show, sid) for sid in member_show_ids(f)]
    else:
        show = db.get(Show, scope_id)
        if show is None:
            raise ApiError(404, "not_found", "Show not found")
        shows = [show]
    old = story_ordering(db, scope_type, scope_id)
    if old is not None:
        db.delete(old)
        db.flush()
    ordering = Ordering(scope_type=scope_type, scope_id=scope_id, kind="story", source_description=source)
    db.add(ordering)
    eps, unmatched = match_lines(db, shows, text)
    for n, ep in enumerate(eps, start=1):
        ordering.entries.append(OrderingEntry(position=float(n), episode_id=ep.id, confidence=confidence))
    return ordering, unmatched


def move(db: Session, scope_type: str, scope_id: str, episode_id: str, after_episode_id: str | None,
         reason: str | None = None) -> ChronologyCorrection:
    if episode_id == after_episode_id:
        raise ApiError(422, "validation_error", "An episode can't follow itself")
    c = ChronologyCorrection(scope_type=scope_type, scope_id=scope_id, episode_id=episode_id,
                             after_episode_id=after_episode_id, reason=reason)
    db.add(c)
    return c


def validate(db: Session, franchise_id: str) -> list[str]:
    """Problems worth a look: crossover parts out of order or split up, and episodes with no air date."""
    order = franchise_order(db, franchise_id)
    pos = {pl.episode.id: i for i, pl in enumerate(order)}
    issues = []
    for ev in events_for(db, set(pos)):
        idx = [pos[p.episode_id] for p in ev.parts if p.episode_id in pos]
        if idx != sorted(idx):
            issues.append(f"{ev.name}: parts are out of part order (check your corrections)")
        elif idx and idx[-1] - idx[0] != len(idx) - 1:
            issues.append(f"{ev.name}: other episodes play between its parts (check your corrections)")
    missing = sum(1 for pl in order if pl.episode.original_air_date is None)
    if missing:
        issues.append(f"{missing} episodes have no air date; they are placed at the end and marked estimated")
    return issues
