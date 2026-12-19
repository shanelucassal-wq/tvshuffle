"""Service links: turn a pasted web address from a streaming service into that service's content ID.

Roku requires every certified video app to accept deep links (contentId + mediaType), but each app picks its own
ID format and Roku doesn't publish them. The web address of a show usually carries the same ID, so the owner
pastes it once on the admin page; the parsed ID can be corrected there if a service turns out to use another.
Roku Autopilot sends the ID as a Roku deep link; the Android apps open the saved address in the service's app
(a deep_link plan, tried before the plain app launch). Nothing here reads or stores any streaming login."""

import re
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import Provider, ServiceLink

# Web domains each service's links come from (checked so a link pasted under the wrong service is caught).
DOMAINS = {
    "netflix": ("netflix.com",),
    "hulu": ("hulu.com",),
    "disney_plus": ("disneyplus.com",),
    "peacock": ("peacocktv.com",),
    "paramount_plus": ("paramountplus.com",),
    "prime_video": ("amazon.com", "primevideo.com"),
    "max": ("max.com", "hbomax.com"),
    "apple_tv": ("tv.apple.com",),
    "espn": ("espn.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "youtube_tv": ("tv.youtube.com",),
}

_NETFLIX = re.compile(r"/(?:title|watch)/(\d+)")
_AMAZON = re.compile(r"/(?:detail|dp)/(?:[^/]+/)?([A-Z0-9]{10})(?:[/?]|$)", re.I)
_APPLE = re.compile(r"(umc\.cmc\.[a-z0-9]+)", re.I)
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def parse(provider_slug: str, url: str) -> str:
    """Content ID from a service's web address. Raises ApiError(422) when it can't be read."""
    url = url.strip()
    u = urlparse(url if "://" in url else "https://" + url)
    host = (u.hostname or "").lower()
    domains = DOMAINS.get(provider_slug)
    if domains and not any(host == d or host.endswith("." + d) for d in domains):
        raise ApiError(422, "wrong_service", f"That address isn't from {domains[0]}")
    path = u.path.rstrip("/")
    segs = [s for s in path.split("/") if s]
    found: str | None = None
    if provider_slug == "netflix":
        m = _NETFLIX.search(path)
        found = m.group(1) if m else None
    elif provider_slug == "prime_video":
        m = _AMAZON.search(path + "/")
        found = m.group(1).upper() if m else None
    elif provider_slug == "apple_tv":
        m = _APPLE.search(path)
        found = m.group(1) if m else None
    elif provider_slug in ("disney_plus", "max"):
        m = _UUID.search(path)
        found = m.group(0) if m else (segs[-1] if segs else None)
    elif provider_slug == "youtube":
        from urllib.parse import parse_qs
        found = parse_qs(u.query).get("v", [None])[0] or (segs[-1] if host == "youtu.be" and segs else None)
    else:
        # Hulu (/series/<slug-uuid>, /watch/<uuid>), Peacock (/.../<number>), Paramount+ (/shows/<slug>, /video/<id>)
        found = segs[-1] if segs else None
    if not found:
        raise ApiError(422, "no_content_id", "Couldn't find the show's ID in that address. Copy it from the show's page.")
    return found[:255]


def find(db: Session, show_id: str, provider_id: str, episode_id: str | None) -> ServiceLink | None:
    q = select(ServiceLink).where(ServiceLink.show_id == show_id, ServiceLink.provider_id == provider_id)
    q = q.where(ServiceLink.episode_id == episode_id) if episode_id else q.where(ServiceLink.episode_id.is_(None))
    return db.scalar(q)


def save(db: Session, show_id: str, provider: Provider, episode_id: str | None, url: str, content_id: str | None = None) -> ServiceLink | None:
    """Create, update or (empty url) delete a link. content_id, when given, overrides the parsed one."""
    link = find(db, show_id, provider.id, episode_id)
    if not url.strip():
        if link:
            db.delete(link)
        return None
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    cid = (content_id or "").strip() or parse(provider.slug, url)
    if link is None:
        link = ServiceLink(show_id=show_id, provider_id=provider.id, episode_id=episode_id, url=url.strip(), content_id=cid)
        db.add(link)
    else:
        link.url, link.content_id = url.strip(), cid
    return link


def android_uri(provider_slug: str, link: ServiceLink, episode_level: bool) -> str:
    """The address the Android apps open for a saved link. Usually the saved web address itself.

    Peacock's Android TV app only accepts https://www.peacocktv.com/deeplink?deeplinkData={...} (its manifest has no
    filter for /watch/ pages), so an episode link from a /watch/ or /watch-online/ page (ending in the episode's ID) is rewritten to that form with action PLAY.
    Format from community reports (Channels DVR stream links), not from Peacock: unverified until tested."""
    if provider_slug == "peacock" and episode_level and "/watch" in urlparse(link.url).path:
        import json
        from urllib.parse import quote

        data = json.dumps({"pvid": link.content_id, "type": "PROGRAMME", "action": "PLAY"}, separators=(",", ":"))
        return "https://www.peacocktv.com/deeplink?deeplinkData=" + quote(data, safe="")
    return link.url


def roku_media_type(provider_slug: str, level: str) -> str:
    """mediaType for a Roku deep link. Prime Video's Roku app is reported to take an ASIN with mediaType=movie for
    every title, episodes included (roku-deeplink-spec, community, unverified). Everything else: episode/series."""
    if provider_slug == "prime_video":
        return "movie"
    return level
