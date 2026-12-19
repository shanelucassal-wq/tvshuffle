from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_device, get_profile
from app.errors import ApiError
from app.models import Device, Episode, LibraryEntry, Profile, Provider, Season, Show
from app.schemas import (
    CatalogSearch,
    EpisodeBrief,
    EpisodeWithStatus,
    LibraryAdd,
    LibraryEntryOut,
    LibraryUpdate,
    SeasonOut,
    ShowCandidate,
    ShowDetail,
    ShowOut,
)
from app.services import engine, tvmaze
from app.services.library import ordered_episodes, status_map, watched_ids
from app.services.seed import suggest_provider_slug

router = APIRouter(tags=["library"])


def episode_brief(e: Episode) -> EpisodeBrief:
    return EpisodeBrief(
        id=e.id, season=e.season_number, episode=e.episode_number, title=e.title,
        runtime_minutes=e.runtime_minutes,
        air_date=e.original_air_date.isoformat() if e.original_air_date else None, is_special=e.is_special,
        image_url=e.image_url,
    )


def show_out(db: Session, s: Show) -> ShowOut:
    return ShowOut(
        id=s.id, title=s.title, year_start=s.year_start, year_end=s.year_end, status=s.status, network=s.network,
        overview=s.overview, poster_url=s.poster_url, backdrop_url=s.backdrop_url or None, episode_count=len(ordered_episodes(db, s.id)),
    )


def entry_out(db: Session, entry: LibraryEntry) -> LibraryEntryOut:
    eps = ordered_episodes(db, entry.show_id, entry.include_specials)
    watched = watched_ids(db, entry.profile_id, [e.id for e in eps])
    nxt = next((e for e in eps if e.id not in watched), None)
    return LibraryEntryOut(
        id=entry.id, show=show_out(db, entry.show),
        preferred_provider=entry.preferred_provider.slug if entry.preferred_provider else None,
        chronology_mode=entry.chronology_mode, status=entry.status, include_specials=entry.include_specials,
        watched_count=len(watched), next_episode=episode_brief(nxt) if nxt else None,
    )


def _provider(db: Session, slug: str | None) -> Provider | None:
    if not slug:
        return None
    p = db.scalar(select(Provider).where(Provider.slug == slug))
    if p is None:
        raise ApiError(422, "unknown_provider", f"Unknown provider '{slug}'")
    return p


def library_entry(db: Session, profile: Profile, entry_id: str) -> LibraryEntry:
    entry = db.get(LibraryEntry, entry_id)
    if entry is None or entry.profile_id != profile.id or entry.status == "removed":
        raise ApiError(404, "not_found", "Library entry not found")
    return entry


@router.get("/catalog/search", response_model=CatalogSearch)
def catalog_search(
    q: str = Query(min_length=1, max_length=100), profile: Profile = Depends(get_profile), db: Session = Depends(get_db)
) -> CatalogSearch:
    results = tvmaze.search(q)
    in_lib = set(db.scalars(
        select(Show.tvmaze_id).join(LibraryEntry, LibraryEntry.show_id == Show.id)
        .where(LibraryEntry.profile_id == profile.id, LibraryEntry.status != "removed")
    ))
    out = []
    for r in results:
        out.append(ShowCandidate(
            **{k: r[k] for k in ("source", "external_id", "title", "year_start", "year_end", "status", "network", "overview", "poster_url")},
            suggested_provider=suggest_provider_slug(r["web_channel"], r["broadcast_network"]),
            in_library=r["external_id"] in in_lib,
        ))
    return CatalogSearch(results=out, attribution=tvmaze.ATTRIBUTION)


@router.get("/library", response_model=list[LibraryEntryOut])
def list_library(profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> list[LibraryEntryOut]:
    entries = db.scalars(
        select(LibraryEntry).join(Show).where(LibraryEntry.profile_id == profile.id, LibraryEntry.status != "removed")
        .order_by(Show.sort_title)
    )
    return [entry_out(db, e) for e in entries]


@router.post("/library", response_model=LibraryEntryOut, status_code=201)
def add_to_library(body: LibraryAdd, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> LibraryEntryOut:
    show, raw = tvmaze.import_show(db, body.show_external.id)
    slug = body.preferred_provider or suggest_provider_slug(raw.get("web_channel"), raw.get("broadcast_network"))
    provider = _provider(db, slug)
    entry = db.scalar(select(LibraryEntry).where(LibraryEntry.profile_id == profile.id, LibraryEntry.show_id == show.id))
    if entry is None:
        entry = LibraryEntry(profile_id=profile.id, show_id=show.id)
        db.add(entry)
    entry.status = "active"
    entry.preferred_provider_id = provider.id if provider else None
    entry.chronology_mode = body.chronology_mode
    entry.include_specials = body.include_specials
    db.commit()
    db.refresh(entry)
    return entry_out(db, entry)


@router.patch("/library/{entry_id}", response_model=LibraryEntryOut)
def update_library(entry_id: str, body: LibraryUpdate, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> LibraryEntryOut:
    entry = library_entry(db, profile, entry_id)
    data = body.model_dump(exclude_unset=True)
    if "preferred_provider" in data:
        p = _provider(db, data.pop("preferred_provider"))
        entry.preferred_provider_id = p.id if p else None
    for k, v in data.items():
        if v is not None:
            setattr(entry, k, v)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()
    db.refresh(entry)
    return entry_out(db, entry)


@router.delete("/library/{entry_id}", status_code=204)
def remove_from_library(entry_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> None:
    """Removes the show from My Shows and from this profile's channels. Viewing history is kept."""
    from app.models import Channel, ChannelItem

    entry = library_entry(db, profile, entry_id)
    entry.status = "removed"
    items = db.scalars(
        select(ChannelItem).join(Channel).where(Channel.profile_id == profile.id, ChannelItem.source_id == entry.show_id)
    )
    for item in items:
        db.delete(item)
    db.flush()
    engine.regenerate_profile(db, profile.id)
    db.commit()


@router.get("/shows/{show_id}", response_model=ShowDetail)
def show_detail(show_id: str, profile: Profile = Depends(get_profile), db: Session = Depends(get_db)) -> ShowDetail:
    show = db.get(Show, show_id)
    if show is None:
        raise ApiError(404, "not_found", "Show not found")
    eps = ordered_episodes(db, show.id, include_specials=True)
    statuses = status_map(db, profile.id, [e.id for e in eps])
    names = {s.season_number: s.name for s in db.scalars(select(Season).where(Season.show_id == show.id))}
    seasons: dict[int, list[EpisodeWithStatus]] = {}
    for e in eps:
        seasons.setdefault(e.season_number, []).append(EpisodeWithStatus(
            **episode_brief(e).model_dump(), overview=e.overview, status=statuses.get(e.id, "unwatched"),
        ))
    return ShowDetail(
        show=show_out(db, show),
        seasons=[SeasonOut(season=n, name=names.get(n), episodes=v) for n, v in sorted(seasons.items(), key=lambda kv: (kv[0] == 0, kv[0]))],
        attribution=tvmaze.ATTRIBUTION,
    )
