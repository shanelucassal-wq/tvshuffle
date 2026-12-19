"""Roku Autopilot (TVShuffle Auto): the PC opens the right Roku app for each program and notices when it ends.

Works through Roku's home-network control API (see roku_ecp.py). Switched on per Roku by the owner on the admin
page. Each show can have a service link (admin page) holding the service's own ID, sent as a Roku deep link;
without one the app's home page opens and the viewer picks the episode. Roku reports play/pause and often
position/duration for the app on screen, which is how the end of a program is noticed.
Nothing is decrypted, recorded or captured."""

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.errors import ApiError
from app.models import (
    Device,
    Episode,
    LibraryEntry,
    PlaybackSession,
    Profile,
    Schedule,
    ScheduleItem,
    Show,
    YouTubeChannel,
    YouTubeVideo,
)
from app.services import engine
from app.services import library as lib
from app.services import roku_ecp as ecp
from app.services import service_links
from app.services.seed import DATA_FILE

log = logging.getLogger("tvshuffle")
YOUTUBE_APP_NAMES = ("youtube",)
GIVE_UP_AFTER = timedelta(hours=3)
YOUTUBE_MEDIA_TYPE = "live"


class EndDetector:
    """Same rules as the Android EndDetector: ended near the reported duration, or stopped after most of the
    expected runtime, after real playback was seen."""

    def __init__(self, expected_runtime_ms: int, credits_margin_ms: int = 30_000, min_share: float = 0.8):
        self.expected, self.margin, self.min_share = expected_runtime_ms, credits_margin_ms, min_share
        self.played_ms = 0
        self.saw_playing = False
        self._since: int | None = None

    def observe(self, now_ms: int, state: str, position_ms: int | None, duration_ms: int | None) -> bool:
        if self._since is not None:
            self.played_ms += max(0, now_ms - self._since)
        self._since = now_ms if state == "playing" else None
        if state == "playing":
            self.saw_playing = True
        if not self.saw_playing:
            return False
        if position_ms is not None and duration_ms and duration_ms > 5 * 60_000 and position_ms >= duration_ms - self.margin:
            return True
        enough = self.expected > 0 and self.played_ms >= self.expected * self.min_share
        return state in ("stopped", "none") and enough


@dataclass
class Watch:
    device_id: str
    ip: str
    profile_id: str
    channel_id: str
    session_id: str
    app_id: str
    detector: EndDetector
    started: float = field(default_factory=time.time)


_watches: dict[str, Watch] = {}
_lock = threading.Lock()


def active(device_id: str) -> Watch | None:
    return _watches.get(device_id)


def stop(device_id: str) -> None:
    with _lock:
        _watches.pop(device_id, None)


def reset() -> None:
    with _lock:
        _watches.clear()


def _roku_ids() -> dict[str, tuple[str | None, str]]:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return {p["slug"]: (p.get("roku_app_id"), p["name"]) for p in data["providers"]}


def _app_id(ip: str, slug: str, name: str) -> str:
    """Prefer what's actually installed on this Roku (matched by name); fall back to the well-known id."""
    fallback, _ = _roku_ids().get(slug, (None, name))
    try:
        installed = ecp.apps(ip)
    except ApiError:
        installed = {}
    wanted = {name.lower(), name.lower().replace("+", " plus"), name.lower().replace("hbo ", "")}
    for app_name, app_id in installed.items():
        if app_name in wanted:
            return app_id
    if fallback:
        return fallback
    raise ApiError(422, "no_roku_app", f"TVShuffle doesn't know the Roku app for {name}")


def check_device(device: Device) -> str:
    if device.platform != "roku" or not device.autopilot:
        raise ApiError(409, "autopilot_off", "Autopilot isn't switched on for this Roku (PC admin page)")
    if not device.lan_ip:
        raise ApiError(409, "roku_address_unknown", "This Roku hasn't reported its network address yet. Restart TVShuffle on it.")
    return device.lan_ip


def launch_episode(db: Session, ip: str, app_id: str, show: Show, prov, ep: Episode) -> str:
    """Open the service's Roku app as close to the episode as its links allow. Returns the level used:
    'episode' (an episode link: mediaType=episode), 'series' (a show link: mediaType=series, the app picks the
    episode from its own bookmarks) or 'app' (no link saved: the app's home page)."""
    link = service_links.find(db, show.id, prov.id, ep.id)
    if link:
        ecp.launch(ip, app_id, content_id=link.content_id, media_type=service_links.roku_media_type(prov.slug, "episode"))
        return "episode"
    link = service_links.find(db, show.id, prov.id, None)
    if link:
        ecp.launch(ip, app_id, content_id=link.content_id, media_type=service_links.roku_media_type(prov.slug, "series"))
        return "series"
    ecp.launch(ip, app_id)
    return "app"


def start(db: Session, device: Device, profile: Profile, slot: ScheduleItem) -> dict:
    """Open the app for this program on the Roku, start a session, and watch for the end."""
    ip = check_device(device)
    sch = db.get(Schedule, slot.schedule_id)
    if slot.item_type == "youtube_video":
        v = db.get(YouTubeVideo, slot.item_id)
        ytc = db.get(YouTubeChannel, v.channel_id)
        app_id = _app_id(ip, "youtube", "YouTube")
        # Deep link by video id with mediaType=live, the form Home Assistant documents for Roku's YouTube app
        # (shortFormVideo only opened the app). To be confirmed on the owner's Roku from the admin test page.
        ecp.launch(ip, app_id, content_id=v.youtube_id, media_type=YOUTUBE_MEDIA_TYPE)
        runtime = v.runtime_minutes or 10
        text = f"YouTube is opening \"{v.title}\" from {ytc.title}. If it just opens YouTube, search for the title."
        title = v.title
    else:
        ep = db.get(Episode, slot.item_id)
        show = db.get(Show, ep.show_id)
        entry = db.scalar(select(LibraryEntry).where(LibraryEntry.profile_id == profile.id, LibraryEntry.show_id == show.id))
        prov = entry.preferred_provider if entry else None
        if prov is None:
            raise ApiError(422, "no_provider", f"Choose a streaming service for {show.title} in My Shows first")
        app_id = _app_id(ip, prov.slug, prov.name)
        kind = launch_episode(db, ip, app_id, show, prov, ep)
        runtime = ep.runtime_minutes or 45
        num = f"Season {ep.season_number}, Episode {ep.episode_number}" if ep.episode_number is not None else "the special"
        title = f"{show.title} S{ep.season_number}E{ep.episode_number or 0}"
        label = num + (f" ({ep.title})" if ep.title else "")
        if kind == "episode":
            where = f"{prov.name} is opening {show.title}, {label}."
        elif kind == "series":
            where = f"{prov.name} is opening {show.title}. It should pick up your next episode: {label}."
        else:
            where = f"{prov.name} is opening. Find {show.title} and play {label}."
        text = where + " TVShuffle will open the next program when it ends."
    for old in db.scalars(select(PlaybackSession).where(PlaybackSession.profile_id == profile.id, PlaybackSession.outcome.is_(None))):
        old.outcome, old.ended_at = "unknown", utcnow()
    sess = PlaybackSession(profile_id=profile.id, device_id=device.id, schedule_item_id=slot.id, item_type=slot.item_type,
                           item_id=slot.item_id, plan_type="open_app", started_at=utcnow())
    db.add(sess)
    if slot.state == "planned":
        slot.state = "playing"
    lib.record(db, profile, slot.item_id, "started", "inferred", device, schedule_item_id=slot.id, item_type=slot.item_type)
    db.commit()
    with _lock:
        _watches[device.id] = Watch(device.id, ip, profile.id, sch.channel_id, sess.id, app_id, EndDetector(runtime * 60_000))
    return {"session_id": sess.id, "title": title, "text": text}


def _state(ps: ecp.PlayerState, app_id: str) -> str:
    if ps.app_id and ps.app_id != app_id:
        return "stopped"  # a different app is on screen now
    return {"play": "playing", "pause": "paused", "buffer": "buffering", "startup": "buffering",
            "stop": "stopped", "close": "stopped"}.get(ps.state, "none")


def _finish(db: Session, w: Watch) -> None:
    from app.api.history import advance_channels_for  # local import avoids a cycle with the API layer

    sess = db.get(PlaybackSession, w.session_id)
    if sess is None or sess.outcome is not None:
        return
    profile, device = db.get(Profile, w.profile_id), db.get(Device, w.device_id)
    sess.outcome, sess.ended_at = "completed", utcnow()
    slot = db.get(ScheduleItem, sess.schedule_item_id) if sess.schedule_item_id else None
    lib.record(db, profile, sess.item_id, "completed", "player_reported", device,
               schedule_item_id=slot.id if slot else None, item_type=sess.item_type)
    if slot:
        slot.state = "completed"
    db.flush()
    if sess.item_type == "episode":
        advance_channels_for(db, profile.id, db.get(Episode, sess.item_id))
    engine.regenerate_profile(db, profile.id)
    db.commit()


def _next_slot(db: Session, w: Watch) -> ScheduleItem | None:
    from app.services.views import slots_for_profile

    now = utcnow()
    for s in slots_for_profile(db, w.profile_id, now, now + timedelta(days=8), states=("planned",)):
        if db.get(Schedule, s.schedule_id).channel_id == w.channel_id:
            return s
    return None


def poll_once(db: Session, now_ms: int | None = None) -> None:
    """Check every Roku being watched; when a program ends, record it and open the next one."""
    for w in list(_watches.values()):
        now = now_ms if now_ms is not None else int(time.time() * 1000)
        sess = db.get(PlaybackSession, w.session_id)
        if sess is None or sess.outcome is not None or time.time() - w.started > GIVE_UP_AFTER.total_seconds():
            stop(w.device_id)  # answered on a TV, superseded, or abandoned
            continue
        try:
            ps = ecp.media_player(w.ip)
        except ApiError as exc:
            log.info("Roku Autopilot: %s", exc.message)
            continue
        if not w.detector.observe(now, _state(ps, w.app_id), ps.position_ms, ps.duration_ms):
            continue
        stop(w.device_id)
        _finish(db, w)
        nxt = _next_slot(db, w)
        if nxt is None:
            continue
        try:
            start(db, db.get(Device, w.device_id), db.get(Profile, w.profile_id), nxt)
        except ApiError as exc:
            log.warning("Roku Autopilot couldn't open the next program: %s", exc.message)
