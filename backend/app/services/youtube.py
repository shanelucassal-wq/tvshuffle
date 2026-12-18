"""YouTube Data API v3 client, OAuth device sign-in, upload discovery and queues.

Official APIs only: OAuth 2.0 for TV and limited-input devices (scope youtube.readonly) and the YouTube Data API.
Videos play in the official embedded player on Android; nothing is downloaded or extracted.
Docs: https://developers.google.com/youtube/v3/guides/auth/devices , https://developers.google.com/youtube/v3

Quota: the default free quota is 10,000 units a day. Every call used here costs 1 unit per page."""

import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__
from app.crypto import decrypt, encrypt
from app.db import utcnow
from app.errors import ApiError
from app.models import (
    AppSetting,
    Provider,
    ProviderAccount,
    StoredSecret,
    ViewingHistory,
    YouTubeChannel,
    YouTubeFollow,
    YouTubeVideo,
)
from app.security import as_utc

DEVICE_CODE_URL = "https://oauth2.googleapis.com/device/code"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
SHORT_MAX_SECONDS = 180  # YouTube Shorts can be up to 3 minutes; the API has no Shorts flag
STALE_AFTER = timedelta(hours=2)
UPLOADS_PER_CHECK = 25

_client: httpx.Client | None = None
_lock = threading.Lock()
_pending: dict[str, dict] = {}  # profile_id -> device-flow state
_access: dict[str, tuple[str, float]] = {}  # profile_id -> (access token, expiry epoch)


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(timeout=20, headers={"User-Agent": f"TVShuffle/{__version__} (personal use)"})
    return _client


def set_client(c: httpx.Client | None) -> None:
    """Tests inject an httpx.Client with a MockTransport here."""
    global _client
    _client = c
    _pending.clear()
    _access.clear()


# ---------- settings (OAuth client entered on the admin page) ----------
def _setting(db: Session, key: str) -> str | None:
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    if row is None:
        return None
    return decrypt(row.value) if row.is_secret else row.value


def _put_setting(db: Session, key: str, value: str, secret: bool = False) -> None:
    row = db.scalar(select(AppSetting).where(AppSetting.key == key))
    stored = encrypt(value) if secret else value
    if row is None:
        db.add(AppSetting(key=key, value=stored, is_secret=secret))
    else:
        row.value, row.is_secret = stored, secret


def client_config(db: Session) -> tuple[str, str] | None:
    cid, secret = _setting(db, "youtube_client_id"), _setting(db, "youtube_client_secret")
    return (cid, secret) if cid and secret else None


def save_client_config(db: Session, client_id: str, client_secret: str) -> None:
    client_id, client_secret = client_id.strip(), client_secret.strip()
    if not client_id.endswith(".apps.googleusercontent.com") or not client_secret:
        raise ApiError(422, "validation_error", "That doesn't look like a Google OAuth client ID and secret")
    _put_setting(db, "youtube_client_id", client_id)
    _put_setting(db, "youtube_client_secret", client_secret, secret=True)
    db.commit()


def _require_config(db: Session) -> tuple[str, str]:
    cfg = client_config(db)
    if cfg is None:
        raise ApiError(409, "youtube_not_configured", "YouTube isn't set up yet. Add the Google client on the PC admin page.")
    return cfg


# ---------- account connection ----------
def _provider(db: Session) -> Provider:
    return db.scalar(select(Provider).where(Provider.slug == "youtube"))


def account(db: Session, profile_id: str) -> ProviderAccount | None:
    prov = _provider(db)
    if prov is None:
        return None
    return db.scalar(select(ProviderAccount).where(
        ProviderAccount.profile_id == profile_id, ProviderAccount.provider_id == prov.id,
        ProviderAccount.connection_type == "oauth", ProviderAccount.is_active.is_(True)))


def _post(url: str, data: dict) -> httpx.Response:
    try:
        return client().post(url, data=data)
    except httpx.HTTPError as exc:
        raise ApiError(502, "youtube_unavailable", f"Could not reach Google: {exc.__class__.__name__}") from exc


def start_sign_in(db: Session, profile_id: str) -> dict:
    cid, _ = _require_config(db)
    r = _post(DEVICE_CODE_URL, {"client_id": cid, "scope": SCOPE})
    if r.status_code != 200:
        raise ApiError(502, "youtube_unavailable", f"Google refused the sign-in request ({r.status_code}). Check the client on the admin page.")
    d = r.json()
    _pending[profile_id] = {"device_code": d["device_code"], "expires": time.time() + int(d.get("expires_in", 1800)),
                            "interval": int(d.get("interval", 5))}
    return {"user_code": d["user_code"], "verification_url": d.get("verification_url") or d.get("verification_uri"),
            "expires_in": int(d.get("expires_in", 1800)), "interval": int(d.get("interval", 5))}


def poll_sign_in(db: Session, profile_id: str) -> str:
    """Returns pending | connected | denied | expired."""
    state = _pending.get(profile_id)
    if state is None:
        return "connected" if account(db, profile_id) else "expired"
    if time.time() > state["expires"]:
        _pending.pop(profile_id, None)
        return "expired"
    cid, secret = _require_config(db)
    r = _post(TOKEN_URL, {"client_id": cid, "client_secret": secret, "device_code": state["device_code"],
                          "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
    body = r.json() if r.content else {}
    if r.status_code == 200 and body.get("refresh_token"):
        _pending.pop(profile_id, None)
        _store_tokens(db, profile_id, body)
        return "connected"
    err = body.get("error")
    if err in ("authorization_pending", "slow_down"):
        return "pending"
    _pending.pop(profile_id, None)
    if err == "access_denied":
        return "denied"
    return "expired"


def _store_tokens(db: Session, profile_id: str, body: dict) -> None:
    prov = _provider(db)
    acct = db.scalar(select(ProviderAccount).where(ProviderAccount.profile_id == profile_id, ProviderAccount.provider_id == prov.id))
    if acct is None:
        acct = ProviderAccount(profile_id=profile_id, provider_id=prov.id)
        db.add(acct)
    if acct.oauth_token_ref:
        old = db.get(StoredSecret, acct.oauth_token_ref)
        if old:
            db.delete(old)
    secret = StoredSecret(ciphertext=encrypt(body["refresh_token"]))
    db.add(secret)
    db.flush()
    acct.connection_type, acct.oauth_token_ref, acct.is_active = "oauth", secret.id, True
    acct.connected_at, acct.disconnected_at = utcnow(), None
    _access[profile_id] = (body["access_token"], time.time() + int(body.get("expires_in", 3600)) - 60)
    db.commit()


def disconnect(db: Session, profile_id: str) -> None:
    """Forget the tokens (and ask Google to revoke them). Followed channels and watched history are kept."""
    acct = account(db, profile_id)
    _access.pop(profile_id, None)
    if acct is None:
        return
    secret = db.get(StoredSecret, acct.oauth_token_ref) if acct.oauth_token_ref else None
    if secret:
        token = decrypt(secret.ciphertext)
        if token:
            try:
                client().post(REVOKE_URL, data={"token": token})
            except httpx.HTTPError:
                pass  # best effort; the token is deleted locally either way
        db.delete(secret)
    acct.oauth_token_ref, acct.is_active, acct.disconnected_at = None, False, utcnow()
    acct.connection_type = "declared"
    db.commit()


def _access_token(db: Session, profile_id: str) -> str:
    tok = _access.get(profile_id)
    if tok and tok[1] > time.time():
        return tok[0]
    acct = account(db, profile_id)
    secret = db.get(StoredSecret, acct.oauth_token_ref) if acct and acct.oauth_token_ref else None
    refresh = decrypt(secret.ciphertext) if secret else None
    if not refresh:
        raise ApiError(409, "youtube_not_connected", "Connect your YouTube account first")
    cid, csecret = _require_config(db)
    r = _post(TOKEN_URL, {"client_id": cid, "client_secret": csecret, "refresh_token": refresh, "grant_type": "refresh_token"})
    if r.status_code != 200:
        if (r.json() if r.content else {}).get("error") == "invalid_grant":
            disconnect(db, profile_id)
            raise ApiError(409, "youtube_not_connected", "YouTube sign-in expired. Connect your account again.")
        raise ApiError(502, "youtube_unavailable", f"Google returned {r.status_code}")
    body = r.json()
    _access[profile_id] = (body["access_token"], time.time() + int(body.get("expires_in", 3600)) - 60)
    return body["access_token"]


def _api(db: Session, profile_id: str, path: str, params: dict) -> dict:
    token = _access_token(db, profile_id)
    try:
        r = client().get(f"{API}/{path}", params=params, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError as exc:
        raise ApiError(502, "youtube_unavailable", f"Could not reach YouTube: {exc.__class__.__name__}") from exc
    if r.status_code == 403 and "quota" in r.text.lower():
        raise ApiError(429, "youtube_quota", "TVShuffle has used today's free YouTube allowance. It resets at midnight Pacific time.")
    if r.status_code == 401:
        _access.pop(profile_id, None)
        raise ApiError(409, "youtube_not_connected", "YouTube sign-in expired. Connect your account again.")
    if r.status_code >= 400:
        raise ApiError(502, "youtube_unavailable", f"YouTube returned {r.status_code}")
    return r.json()


# ---------- channels ----------
def _thumb(snippet: dict) -> str | None:
    t = snippet.get("thumbnails") or {}
    for k in ("high", "medium", "default"):
        if t.get(k, {}).get("url"):
            return t[k]["url"]
    return None


def upsert_channel(db: Session, youtube_id: str, title: str, thumb: str | None, uploads: str | None = None) -> YouTubeChannel:
    ch = db.scalar(select(YouTubeChannel).where(YouTubeChannel.youtube_id == youtube_id))
    if ch is None:
        ch = YouTubeChannel(youtube_id=youtube_id, title=title)
        db.add(ch)
    ch.title, ch.thumbnail_url = title or ch.title, thumb or ch.thumbnail_url
    if uploads:
        ch.uploads_playlist_id = uploads
    db.flush()
    return ch


def subscriptions(db: Session, profile_id: str, max_pages: int = 10) -> list[YouTubeChannel]:
    out, token = [], None
    for _ in range(max_pages):
        params = {"part": "snippet", "mine": "true", "maxResults": 50, "order": "alphabetical"}
        if token:
            params["pageToken"] = token
        data = _api(db, profile_id, "subscriptions", params)
        for it in data.get("items", []):
            sn = it["snippet"]
            out.append(upsert_channel(db, sn["resourceId"]["channelId"], sn.get("title", ""), _thumb(sn)))
        token = data.get("nextPageToken")
        if not token:
            break
    db.commit()
    return out


def lookup_channel(db: Session, profile_id: str, youtube_id: str | None = None, handle: str | None = None) -> YouTubeChannel:
    params = {"part": "snippet,contentDetails"}
    if handle:
        params["forHandle"] = handle if handle.startswith("@") else f"@{handle}"
    else:
        params["id"] = youtube_id
    data = _api(db, profile_id, "channels", params)
    items = data.get("items") or []
    if not items:
        raise ApiError(404, "not_found", "YouTube channel not found")
    it = items[0]
    uploads = it.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    ch = upsert_channel(db, it["id"], it["snippet"].get("title", ""), _thumb(it["snippet"]), uploads)
    db.commit()
    return ch


_DUR = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def parse_duration(iso: str | None) -> int | None:
    if not iso:
        return None
    m = _DUR.fullmatch(iso)
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def refresh_channel(db: Session, profile_id: str, ch: YouTubeChannel) -> int:
    """Discover the channel's latest uploads. Returns the number of new videos."""
    if not ch.uploads_playlist_id:
        ch = lookup_channel(db, profile_id, youtube_id=ch.youtube_id)
    data = _api(db, profile_id, "playlistItems", {"part": "contentDetails", "playlistId": ch.uploads_playlist_id,
                                                  "maxResults": UPLOADS_PER_CHECK})
    ids = [it["contentDetails"]["videoId"] for it in data.get("items", [])]
    new = 0
    if ids:
        vdata = _api(db, profile_id, "videos", {"part": "snippet,contentDetails,status", "id": ",".join(ids)})
        for v in vdata.get("items", []):
            sn, cd, st = v["snippet"], v.get("contentDetails", {}), v.get("status", {})
            row = db.scalar(select(YouTubeVideo).where(YouTubeVideo.youtube_id == v["id"]))
            if row is None:
                row = YouTubeVideo(youtube_id=v["id"], channel_id=ch.id, title=sn.get("title", ""), published_at=_ts(sn["publishedAt"]))
                db.add(row)
                new += 1
            dur = parse_duration(cd.get("duration"))
            row.title, row.duration_seconds, row.thumbnail_url = sn.get("title", row.title), dur, _thumb(sn)
            row.published_at = _ts(sn["publishedAt"])
            row.is_short = dur is not None and dur <= SHORT_MAX_SECONDS
            row.is_live = sn.get("liveBroadcastContent", "none") != "none"
            row.embeddable = bool(st.get("embeddable", True))
    ch.last_checked_at = utcnow()
    db.commit()
    return new


def refresh_profile(db: Session, profile_id: str, force: bool = False) -> int:
    if account(db, profile_id) is None:
        return 0
    new = 0
    now = utcnow()
    for f in follows(db, profile_id):
        if not f.active:
            continue
        last = f.channel.last_checked_at
        if force or last is None or now - as_utc(last) > STALE_AFTER:
            new += refresh_channel(db, profile_id, f.channel)
    return new


# ---------- follows and queues ----------
def follows(db: Session, profile_id: str) -> list[YouTubeFollow]:
    return list(db.scalars(select(YouTubeFollow).where(YouTubeFollow.profile_id == profile_id)
                           .order_by(YouTubeFollow.priority, YouTubeFollow.created_at)))


def follow(db: Session, profile_id: str, ch: YouTubeChannel) -> YouTubeFollow:
    f = db.scalar(select(YouTubeFollow).where(YouTubeFollow.profile_id == profile_id, YouTubeFollow.channel_id == ch.id))
    if f is None:
        prio = max((x.priority for x in follows(db, profile_id)), default=-1) + 1
        f = YouTubeFollow(profile_id=profile_id, channel_id=ch.id, priority=prio)
        db.add(f)
        db.flush()
    return f


def done_video_ids(db: Session, profile_id: str) -> set[str]:
    """Videos to leave out of queues: watched to the end or skipped/excluded in TVShuffle."""
    return set(db.scalars(select(ViewingHistory.item_id).where(
        ViewingHistory.profile_id == profile_id, ViewingHistory.item_type == "youtube_video",
        ViewingHistory.status.in_(("completed", "skipped")))))


def channel_queue(db: Session, profile_id: str, channel_id: str, done: set[str] | None = None,
                  rules: YouTubeFollow | None = None) -> list[YouTubeVideo]:
    """Playable, unwatched videos of one channel, following the profile's rules for it."""
    rules = rules or db.scalar(select(YouTubeFollow).where(YouTubeFollow.profile_id == profile_id, YouTubeFollow.channel_id == channel_id))
    done = done if done is not None else done_video_ids(db, profile_id)
    vids = list(db.scalars(select(YouTubeVideo).where(YouTubeVideo.channel_id == channel_id)))
    exclude_shorts = rules.exclude_shorts if rules else True
    vids = [v for v in vids if v.id not in done and v.embeddable and not v.is_live and not (exclude_shorts and v.is_short)]
    newest = (rules.sort_order if rules else "newest") == "newest"
    vids.sort(key=lambda v: as_utc(v.published_at), reverse=newest)
    return vids[: rules.max_videos if rules else 10]


@dataclass
class QueueEntry:
    video: YouTubeVideo
    channel: YouTubeChannel


def queue(db: Session, profile_id: str, mode: str = "rotate", limit: int = 50) -> list[QueueEntry]:
    """The YouTube queue across followed channels.
    rotate: one from each channel in priority order, repeating. newest: everything by upload date.
    priority: all of the first channel, then the next."""
    done = done_video_ids(db, profile_id)
    per = [(f.channel, channel_queue(db, profile_id, f.channel_id, done, f)) for f in follows(db, profile_id) if f.active]
    out: list[QueueEntry] = []
    if mode == "newest":
        out = [QueueEntry(v, ch) for ch, vids in per for v in vids]
        out.sort(key=lambda e: as_utc(e.video.published_at), reverse=True)
    elif mode == "priority":
        out = [QueueEntry(v, ch) for ch, vids in per for v in vids]
    else:
        i = 0
        while any(i < len(vids) for _, vids in per):
            out += [QueueEntry(vids[i], ch) for ch, vids in per if i < len(vids)]
            i += 1
    return out[:limit]
