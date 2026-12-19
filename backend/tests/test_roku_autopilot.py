from datetime import UTC, datetime

import httpx
import pytest

from app.db import set_now
from app.services import roku_autopilot as ap
from app.services import roku_ecp
from tests.conftest import auth, pair_device

APPS = """<apps><app id="12">Netflix</app><app id="593099">Peacock TV</app><app id="31440">Paramount Plus</app><app id="837">YouTube</app></apps>"""


class FakeRoku:
    def __init__(self):
        self.launched: list[str] = []
        self.player = '<player state="close" error="false"/>'
        self.blocked = False
        self.active = None
        self.catalog = {"The Blacklist": "593099"}  # what Roku Search can open, by show title -> app id
        self.searches: list[dict] = []

    def handler(self, req: httpx.Request) -> httpx.Response:
        assert req.url.host == "192.168.12.81" and req.url.port == 8060
        if self.blocked:
            return httpx.Response(403)
        if req.url.path == "/query/apps":
            return httpx.Response(200, text=APPS)
        if req.url.path.startswith("/launch/"):
            self.launched.append(req.url.path.split("/")[-1] + (f"?{req.url.query.decode()}" if req.url.query else ""))
            return httpx.Response(200)
        if req.url.path == "/search/browse":
            q = dict(req.url.params)
            self.searches.append(q)
            if q.get("launch") == "true" and self.catalog.get(q.get("keyword")) == q.get("provider-id"):
                self.active = q["provider-id"]
            return httpx.Response(200)
        if req.url.path == "/query/active-app":
            app = f'<app id="{self.active}">x</app>' if self.active else "<app>Roku</app>"
            return httpx.Response(200, text=f"<active-app>{app}</active-app>")
        if req.url.path == "/query/media-player":
            return httpx.Response(200, text=self.player)
        return httpx.Response(404)

    def playing(self, app_id: str, state: str, pos_s: int, dur_s: int):
        self.player = (f'<player state="{state}" error="false"><plugin id="{app_id}" name="x"/>'
                       f'<position>{pos_s * 1000} ms</position><duration>{dur_s * 1000} ms</duration></player>')


@pytest.fixture
def roku():
    fake = FakeRoku()
    roku_ecp.set_client(httpx.Client(transport=httpx.MockTransport(fake.handler)))
    roku_ecp._sleep = lambda s: None
    ap.reset()
    yield fake
    roku_ecp.set_client(None)
    ap.reset()


def setup_roku(client, autopilot=True):
    token, device_id = pair_device(client, platform="roku", model="TCL 43S310R")
    pid = client.get("/v1/profiles", headers=auth(token)).json()[0]["id"]
    h = auth(token, pid)
    assert client.post("/v1/devices/me/network", json={"lan_ip": "192.168.12.81"}, headers=h).status_code == 204
    if autopilot:
        r = client.post(f"/admin/devices/{device_id}/autopilot", follow_redirects=False)
        assert "Autopilot%20is%20on" in r.headers["location"]
    return h


def lineup(client, h):
    set_now(datetime(2026, 12, 19, 1, 5, tzinfo=UTC))  # 8:05 PM New York: tonight's block is running
    for sid in (3, 1):  # The Blacklist (NBC -> Peacock), Survivor (CBS -> Paramount+)
        client.post("/v1/library", json={"show_external": {"id": sid}}, headers=h)
    lib = {e["show"]["title"]: e["show"]["id"] for e in client.get("/v1/library", headers=h).json()}
    ch = client.post("/v1/channels", json={"name": "Evening"}, headers=h).json()
    client.post(f"/v1/channels/{ch['id']}/items", json={"source_id": lib["The Blacklist"]}, headers=h)
    client.post(f"/v1/channels/{ch['id']}/items", json={"source_id": lib["Survivor"]}, headers=h)
    return ch, client.get("/v1/guide", headers=h).json()["slots"]


def test_only_private_addresses_are_accepted(owner_client, roku):
    h = setup_roku(owner_client, autopilot=False)
    assert owner_client.post("/v1/devices/me/network", json={"lan_ip": "8.8.8.8"}, headers=h).status_code == 422


def test_autopilot_off_means_manual_only(owner_client, roku):
    h = setup_roku(owner_client, autopilot=False)
    _, slots = lineup(owner_client, h)
    plan = owner_client.get("/v1/playback/resolve", params={"item_id": slots[0]["item"]["id"], "platform": "roku"}, headers=h).json()
    assert [p["type"] for p in plan["plans"]] == ["manual"]
    r = owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "autopilot_off"
    assert roku.launched == []


def test_launches_app_detects_end_and_opens_next_program(owner_client, roku, db):
    h = setup_roku(owner_client)
    ch, slots = lineup(owner_client, h)
    plan = owner_client.get("/v1/playback/resolve", params={"item_id": slots[0]["item"]["id"], "platform": "roku"}, headers=h).json()
    assert plan["plans"][0]["type"] == "open_app"
    out = owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h).json()
    # Peacock, matched by its installed name, opened on the show through Roku Search.
    assert roku.launched == [] and roku.active == "593099"
    assert roku.searches[0]["keyword"] == "The Blacklist" and roku.searches[0]["season"] == "1"
    assert "Peacock is opening The Blacklist. Play Season 1, Episode 1" in out["text"]

    # Not playing yet, then playing, then reaching the credits of a 43-minute episode.
    ap.poll_once(db, now_ms=0)
    roku.playing("593099", "play", 60, 43 * 60)
    ap.poll_once(db, now_ms=60_000)
    assert ap.active(next(iter(ap._watches))) is not None
    roku.playing("593099", "play", 43 * 60 - 15, 43 * 60)
    ap.poll_once(db, now_ms=43 * 60_000)

    # Roku Search couldn't open Survivor on Paramount+, so the app's home page opened instead.
    assert roku.launched == ["31440"]
    hist = owner_client.get("/v1/history", headers=h).json()
    done = [x for x in hist if x["status"] == "completed"]
    assert len(done) == 1 and done[0]["source"] == "player_reported" and done[0]["title"].startswith("The Blacklist")
    items = owner_client.get(f"/v1/channels/{ch['id']}", headers=h).json()["items"]
    assert items[0]["next_episode"]["episode"] == 2


def test_stopping_early_is_not_finished_and_answering_on_tv_stops_watching(owner_client, roku, db):
    h = setup_roku(owner_client)
    _, slots = lineup(owner_client, h)
    out = owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h).json()
    roku.playing("593099", "play", 60, 43 * 60)
    ap.poll_once(db, now_ms=0)
    roku.player = '<player state="close" error="false"/>'
    ap.poll_once(db, now_ms=5 * 60_000)
    assert roku.launched == [] and len(roku.searches) == 1
    assert [x for x in owner_client.get("/v1/history", headers=h).json() if x["status"] == "completed"] == []
    owner_client.post(f"/v1/playback/sessions/{out['session_id']}/outcome", json={"outcome": "partial"}, headers=h)
    db.expire_all()
    ap.poll_once(db, now_ms=6 * 60_000)
    assert ap._watches == {}


def test_roku_control_setting_off_gives_clear_message(owner_client, roku):
    h = setup_roku(owner_client)
    _, slots = lineup(owner_client, h)
    roku.blocked = True
    r = owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h)
    assert r.status_code == 409 and "Control by mobile apps" in r.json()["error"]["message"]


def test_end_detector_rules():
    d = ap.EndDetector(43 * 60_000)
    assert not d.observe(0, "stopped", None, None)
    d.observe(0, "playing", 0, None)
    assert not d.observe(10 * 60_000, "stopped", None, None)
    d2 = ap.EndDetector(43 * 60_000)
    d2.observe(0, "playing", None, None)
    assert d2.observe(36 * 60_000, "none", None, None)
