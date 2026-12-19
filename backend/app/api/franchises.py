"""Franchises (Phase 4): connected shows played in air, story or franchise order. Read and create here; building
crossovers, importing story orders and moving episodes are done on the PC admin page, where typing is easy."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_profile
from app.errors import ApiError
from app.models import ChannelItem, CrossoverEvent, Franchise, FranchiseMembership, Profile, Show
from app.schemas import EpisodeBrief, FranchiseIn, FranchiseOrderEntry, FranchiseOut, FranchiseShow
from app.services import chronology, engine
from app.services.library import watched_ids

router = APIRouter(prefix="/franchises", tags=["franchises"])


def franchise_out(db: Session, f: Franchise) -> FranchiseOut:
    shows = [db.get(Show, m.show_id) for m in f.members]
    return FranchiseOut(
        id=f.id, name=f.name, description=f.description,
        shows=[FranchiseShow(id=s.id, title=s.title) for s in shows if s],
        episode_count=len(chronology.air_order(db, chronology.member_show_ids(f))),
        crossover_count=db.scalar(select(func.count()).select_from(CrossoverEvent).where(CrossoverEvent.franchise_id == f.id)) or 0,
        has_story_order=chronology.story_ordering(db, "franchise", f.id) is not None,
    )


def create(db: Session, name: str, show_ids: list[str], description: str | None = None) -> Franchise:
    shows = [db.get(Show, sid) for sid in dict.fromkeys(show_ids)]
    if any(s is None for s in shows):
        raise ApiError(422, "not_found", "One of those shows isn't in TVShuffle yet. Add it in My Shows first.")
    f = Franchise(name=name.strip(), description=description)
    f.members = [FranchiseMembership(show_id=s.id) for s in shows]
    db.add(f)
    db.flush()
    return f


@router.get("", response_model=list[FranchiseOut])
def list_franchises(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[FranchiseOut]:
    return [franchise_out(db, f) for f in db.scalars(select(Franchise).order_by(Franchise.name))]


@router.post("", response_model=FranchiseOut, status_code=201)
def create_franchise(body: FranchiseIn, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> FranchiseOut:
    f = create(db, body.name, body.show_ids, body.description)
    db.commit()
    return franchise_out(db, f)


@router.get("/{franchise_id}", response_model=FranchiseOut)
def get_franchise(franchise_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> FranchiseOut:
    f = db.get(Franchise, franchise_id)
    if f is None:
        raise ApiError(404, "not_found", "Franchise not found")
    return franchise_out(db, f)


@router.get("/{franchise_id}/order", response_model=list[FranchiseOrderEntry])
def order(franchise_id: str, mode: Literal["franchise", "story", "broadcast"] = "franchise",
          offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=2000),
          profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[FranchiseOrderEntry]:
    if db.get(Franchise, franchise_id) is None:
        raise ApiError(404, "not_found", "Franchise not found")
    placed = chronology.franchise_order(db, franchise_id, mode)
    watched = watched_ids(db, profile.id, [pl.episode.id for pl in placed])
    titles: dict[str, str] = {}
    out = []
    for i, pl in enumerate(placed[offset:offset + limit], start=offset):
        e = pl.episode
        if e.show_id not in titles:
            titles[e.show_id] = db.get(Show, e.show_id).title
        out.append(FranchiseOrderEntry(
            position=i + 1, confidence=pl.confidence, note=pl.note, crossover=pl.crossover, watched=e.id in watched,
            episode=EpisodeBrief(id=e.id, season=e.season_number, episode=e.episode_number, title=e.title,
                                 runtime_minutes=e.runtime_minutes, is_special=e.is_special, show=titles[e.show_id],
                                 air_date=e.original_air_date.isoformat() if e.original_air_date else None)))
    return out


@router.delete("/{franchise_id}", status_code=204)
def delete_franchise(franchise_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> None:
    f = db.get(Franchise, franchise_id)
    if f is None:
        raise ApiError(404, "not_found", "Franchise not found")
    for item in db.scalars(select(ChannelItem).where(ChannelItem.source_type == "franchise", ChannelItem.source_id == f.id)):
        db.delete(item)
    db.delete(f)
    db.commit()
    from app.models import Channel

    for ch in db.scalars(select(Channel)):
        engine.regenerate_channel(db, ch)
    db.commit()
