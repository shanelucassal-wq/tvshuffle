"""TVmaze client and importer. TVmaze is free, needs no key, and is licensed CC BY-SA (attribution required).
API: https://www.tvmaze.com/api . Rate limit: at least 20 calls per 10 seconds per IP."""

import html
import re
from datetime import UTC, date, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.db import utcnow
from app.errors import ApiError
from app.models import Episode, Season, Show

BASE_URL = "https://api.tvmaze.com"
ATTRIBUTION = "Show data from TVmaze (tvmaze.com), CC BY-SA 4.0"

_client: httpx.Client | None = None


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            base_url=BASE_URL, timeout=15, headers={"User-Agent": f"TVShuffle/{__version__} (personal use)"}
        )
    return _client


def set_client(c: httpx.Client | None) -> None:
    """Tests inject an httpx.Client with a MockTransport here."""
    global _client
    _client = c


def _get(path: str, params: dict | None = None):
    try:
        r = client().get(path, params=params)
    except httpx.HTTPError as exc:
        raise ApiError(502, "metadata_unavailable", f"Could not reach TVmaze: {exc.__class__.__name__}") from exc
    if r.status_code == 404:
        raise ApiError(404, "not_found", "Show not found on TVmaze")
    if r.status_code == 429:
        raise ApiError(429, "rate_limited", "TVmaze is busy; try again in a few seconds")
    if r.status_code >= 400:
        raise ApiError(502, "metadata_unavailable", f"TVmaze returned {r.status_code}")
    return r.json()


def clean_html(text: str | None) -> str | None:
    if not text:
        return None
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip() or None


def _year(d: str | None) -> int | None:
    return int(d[:4]) if d else None


def _date(d: str | None) -> date | None:
    return date.fromisoformat(d) if d else None


def _stamp(s: str | None) -> datetime | None:
    if not s:
        return None
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt.astimezone(UTC)


def candidate(show: dict) -> dict:
    web = (show.get("webChannel") or {}).get("name")
    net = (show.get("network") or {}).get("name")
    return {
        "source": "tvmaze",
        "external_id": show["id"],
        "title": show.get("name"),
        "year_start": _year(show.get("premiered")),
        "year_end": _year(show.get("ended")),
        "status": show.get("status"),
        "network": web or net,
        "web_channel": web,
        "broadcast_network": net,
        "overview": clean_html(show.get("summary")),
        "poster_url": (show.get("image") or {}).get("medium"),
    }


def backdrop(tvmaze_id: int) -> str:
    """The show's main wide background image (TVmaze /images), or "" when it has none or the call fails."""
    try:
        imgs = _get(f"/shows/{tvmaze_id}/images")
    except ApiError:
        return ""
    bgs = [i for i in imgs or [] if i.get("type") == "background"]
    bgs.sort(key=lambda i: not i.get("main"))
    for i in bgs:
        res = i.get("resolutions") or {}
        url = (res.get("original") or res.get("medium") or {}).get("url")
        if url:
            return url
    return ""


def backfill_artwork(db: Session, pause_seconds: float = 2.0) -> int:
    """Re-import shows that were added before artwork was stored (backdrop_url still NULL). Returns how many."""
    import time

    done = 0
    for show in list(db.scalars(select(Show).where(Show.backdrop_url.is_(None), Show.tvmaze_id.is_not(None)))):
        try:
            import_show(db, show.tvmaze_id)
            db.commit()
            done += 1
        except Exception:  # noqa: BLE001 - one bad show must not stop the rest; it is retried next start
            db.rollback()
        time.sleep(pause_seconds)  # stay well inside TVmaze's rate limit
    return done


def search(query: str) -> list[dict]:
    data = _get("/search/shows", {"q": query})
    return [candidate(item["show"]) for item in data][:20]


def import_show(db: Session, tvmaze_id: int) -> tuple[Show, dict]:
    """Create or refresh a show with all seasons and episodes. Returns (show, raw candidate)."""
    data = _get(f"/shows/{tvmaze_id}", {"embed[]": ["seasons", "episodes"]})
    embedded = data.get("_embedded") or {}
    # Specials are fetched separately so regular episode numbering stays clean.
    try:
        specials = [e for e in _get(f"/shows/{tvmaze_id}/episodes", {"specials": 1}) if e.get("number") is None]
    except ApiError:
        specials = []

    show = db.scalar(select(Show).where(Show.tvmaze_id == tvmaze_id))
    if show is None:
        show = Show(tvmaze_id=tvmaze_id, title=data["name"], sort_title=data["name"])
        db.add(show)
    ext = data.get("externals") or {}
    show.title = data["name"]
    show.sort_title = re.sub(r"^(the|a|an)\s+", "", data["name"], flags=re.I)
    show.year_start, show.year_end = _year(data.get("premiered")), _year(data.get("ended"))
    show.status = data.get("status")
    show.overview = clean_html(data.get("summary"))
    show.poster_url = (data.get("image") or {}).get("medium")
    show.network = ((data.get("webChannel") or {}).get("name")) or ((data.get("network") or {}).get("name"))
    show.default_runtime_minutes = data.get("averageRuntime") or data.get("runtime")
    show.imdb_id = ext.get("imdb")
    show.tvdb_id = ext.get("thetvdb")
    show.backdrop_url = backdrop(tvmaze_id)
    show.metadata_source = "tvmaze"
    show.metadata_refreshed_at = utcnow()
    db.flush()

    seasons = {s.season_number: s for s in db.scalars(select(Season).where(Season.show_id == show.id))}
    for s in embedded.get("seasons", []):
        num = s.get("number")
        if num is None:
            continue
        row = seasons.get(num)
        if row is None:
            row = Season(show_id=show.id, season_number=num)
            db.add(row)
            seasons[num] = row
        row.name = s.get("name") or None
        row.air_date = _date(s.get("premiereDate"))
    db.flush()

    existing = {e.tvmaze_id: e for e in db.scalars(select(Episode).where(Episode.show_id == show.id))}
    for e in list(embedded.get("episodes", [])) + specials:
        row = existing.get(e["id"])
        if row is None:
            row = Episode(show_id=show.id, tvmaze_id=e["id"], season_number=e.get("season") or 0)
            db.add(row)
            existing[e["id"]] = row
        row.season_number = e.get("season") or 0
        row.episode_number = e.get("number")
        row.is_special = e.get("number") is None or e.get("type", "regular") != "regular"
        row.title = e.get("name")
        row.overview = clean_html(e.get("summary"))
        row.runtime_minutes = e.get("runtime") or show.default_runtime_minutes
        img = e.get("image") or {}
        row.image_url = img.get("original") or img.get("medium")
        row.original_air_date = _date(e.get("airdate"))
        row.airstamp = _stamp(e.get("airstamp"))
        season = seasons.get(row.season_number)
        row.season_id = season.id if season else None
    db.flush()
    return show, candidate(data)
