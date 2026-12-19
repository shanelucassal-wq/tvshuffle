"""The phone companion app at /app: sign-in, the cookie+header rule, and driving the API from the phone."""

from fastapi.testclient import TestClient

from app.main import create_app
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Device
from tests.conftest import OWNER
from tests.test_roku_autopilot import lineup, roku, setup_roku  # noqa: F401  (fixture)

WEB = {"X-TVS-Web": "1"}


def phone(owner_client):
    """A separate browser (no admin cookie) signed in through the phone app."""
    c = TestClient(owner_client.app)
    r = c.post("/app/login", data={"email": OWNER["email"], "password": OWNER["password"]})
    assert r.status_code == 200 and r.json()["ok"]
    assert "tvs_app" in c.cookies
    return c


def test_page_and_assets_are_served(client):
    assert "TVShuffle" in client.get("/app").text
    assert client.get("/app/manifest.webmanifest").json()["start_url"] == "/app"
    for f in ("app.js", "icon-192.png", "icon-512.png", "apple-touch-icon.png", "wordmark.png"):
        assert client.get("/app/static/" + f).status_code == 200, f


def test_wrong_password_is_refused(owner_client):
    c = TestClient(owner_client.app)
    r = c.post("/app/login", data={"email": OWNER["email"], "password": "nope"})
    assert r.status_code == 401 and "tvs_app" not in c.cookies


def test_cookie_needs_the_header(owner_client):
    c = phone(owner_client)
    assert c.get("/v1/profiles").status_code == 401  # cookie alone (e.g. a link on another site) is not enough
    profiles = c.get("/v1/profiles", headers=WEB).json()
    assert profiles[0]["name"] == OWNER["profile_name"]
    assert TestClient(owner_client.app).get("/v1/profiles", headers=WEB).status_code == 401  # header alone neither


def test_phone_can_build_a_channel_and_binge(owner_client):
    c = phone(owner_client)
    pid = c.get("/v1/profiles", headers=WEB).json()[0]["id"]
    h = {**WEB, "X-Profile-Id": pid}
    assert c.post("/v1/library", json={"show_external": {"id": 1}}, headers=h).status_code in (200, 201)
    show_id = c.get("/v1/library", headers=h).json()[0]["show"]["id"]
    ch = c.post("/v1/channels", json={"name": "Phone made"}, headers=h).json()
    assert c.post(f"/v1/channels/{ch['id']}/items", json={"source_id": show_id}, headers=h).status_code == 201
    assert c.post("/v1/binge", json={"source_type": "show", "source_id": show_id}, headers=h).json()["active"]
    assert c.get("/v1/home", headers=h).json()["now"]["binge"] is True
    # Only one "Phone app" device is created, however many requests the phone makes.
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Device).where(Device.platform == "web")) == 1


def test_phone_plays_on_a_roku(owner_client, roku):  # noqa: F811
    h_roku = setup_roku(owner_client)
    _, slots = lineup(owner_client, h_roku)
    c = phone(owner_client)
    rokus = c.get("/app/rokus", headers=WEB).json()["rokus"]
    assert len(rokus) == 1 and rokus[0]["ready"]
    h = {**WEB, "X-Profile-Id": h_roku["X-Profile-Id"]}
    out = c.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"], "device_id": rokus[0]["id"]}, headers=h)
    assert out.status_code == 200, out.text
    assert roku.launched == ["593099"]
    bad = c.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"], "device_id": "nope"}, headers=h)
    assert bad.status_code == 404
    assert c.get("/app/rokus").status_code == 401
