"""Roku External Control Protocol (ECP) client, used only by Roku Autopilot.

ECP is Roku's documented home-network control API (the same one Roku's own phone remote uses):
https://developer.roku.com/docs/developer-program/dev-tools/external-control-api.md
Here the TVShuffle server on the owner's PC acts as the remote. Roku's rules forbid a Roku *app* from sending
ECP commands; the TVShuffle Roku app never does. Requires the Roku setting
Settings > System > Advanced system settings > Control by mobile apps = Enabled/Permissive."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass

import httpx

from app.errors import ApiError

_client: httpx.Client | None = None


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(timeout=5)
    return _client


def set_client(c: httpx.Client | None) -> None:
    global _client
    _client = c


def _url(ip: str, path: str) -> str:
    return f"http://{ip}:8060/{path}"


def _call(method: str, ip: str, path: str, params: dict | None = None) -> httpx.Response:
    try:
        r = client().request(method, _url(ip, path), params=params)
    except httpx.HTTPError as exc:
        raise ApiError(502, "roku_unreachable", f"Couldn't reach the Roku at {ip}. Is it on and on the same network?") from exc
    if r.status_code in (401, 403):
        raise ApiError(409, "roku_control_off", "The Roku blocked the PC. On the Roku: Settings > System > Advanced system "
                       "settings > Control by mobile apps, set it to Enabled or Permissive.")
    if r.status_code >= 400:
        raise ApiError(502, "roku_error", f"The Roku answered {r.status_code}")
    return r


def apps(ip: str) -> dict[str, str]:
    """Installed apps: lower-case name -> app id."""
    root = ET.fromstring(_call("GET", ip, "query/apps").text)
    return {(a.text or "").strip().lower(): a.get("id", "") for a in root.findall("app")}


def launch(ip: str, app_id: str, content_id: str | None = None, media_type: str | None = None) -> None:
    params = {}
    if content_id:
        params["contentId"] = content_id
    if media_type:
        params["mediaType"] = media_type
    _call("POST", ip, f"launch/{app_id}", params or None)


@dataclass
class PlayerState:
    state: str  # play, pause, buffer, stop, close, none
    app_id: str | None
    position_ms: int | None
    duration_ms: int | None


def _ms(text: str | None) -> int | None:
    if not text:
        return None
    try:
        return int(text.strip().split()[0])
    except ValueError:
        return None


def media_player(ip: str) -> PlayerState:
    root = ET.fromstring(_call("GET", ip, "query/media-player").text)
    plugin = root.find("plugin")
    return PlayerState(
        state=root.get("state", "none"),
        app_id=plugin.get("id") if plugin is not None else None,
        position_ms=_ms(root.findtext("position")),
        duration_ms=_ms(root.findtext("duration")),
    )
