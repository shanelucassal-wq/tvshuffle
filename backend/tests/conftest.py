import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="tvshuffle-test-")
os.environ["TVSHUFFLE_DATABASE_URL"] = f"sqlite:///{Path(_tmp) / 'test.db'}"
os.environ["TVSHUFFLE_SECRET_KEY"] = "test-secret"
os.environ["TVSHUFFLE_YOUTUBE_BACKGROUND_REFRESH"] = "false"
os.environ["TVSHUFFLE_ROKU_AUTOPILOT_LOOP"] = "false"
os.environ["TVSHUFFLE_ARTWORK_BACKFILL"] = "false"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402

BACKEND = Path(__file__).resolve().parent.parent
OWNER = {"display_name": "Owner", "email": "owner@example.com", "password": "correct horse battery", "profile_name": "Main"}


def alembic_config() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(autouse=True)
def fake_metadata():
    from app.db import set_now
    from app.services import tvmaze
    from tests.fake_tvmaze import make_client

    tvmaze.set_client(make_client())
    yield
    tvmaze.set_client(None)
    set_now(None)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    command.upgrade(alembic_config(), "head")
    yield


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def owner_client(client):
    """Client with the owner account created and signed in to the admin page."""
    r = client.post("/admin/setup", data=OWNER, follow_redirects=False)
    assert r.status_code == 303
    return client


def pair_device(client, platform="android_tv", model="Test TV"):
    """Full pairing flow; returns (device_token, device_id). Requires the owner session on `client`."""
    start = client.post("/v1/devices/pair/start", json={"platform": platform, "model": model, "app_version": "0.1.0"}).json()
    r = client.post("/v1/devices/pair/approve", json={"code": start["code"]})
    assert r.status_code == 200, r.text
    poll = client.get(f"/v1/devices/pair/{start['pairing_id']}", headers={"X-Poll-Secret": start["poll_secret"]}).json()
    assert poll["status"] == "approved"
    return poll["device_token"], poll["device_id"]


def auth(token, profile_id=None):
    h = {"Authorization": f"Bearer {token}"}
    if profile_id:
        h["X-Profile-Id"] = profile_id
    return h


@pytest.fixture
def tv(owner_client):
    """(client, headers) for a paired Android TV using the owner's first profile."""
    token, _ = pair_device(owner_client)
    pid = owner_client.get("/v1/profiles", headers=auth(token)).json()[0]["id"]
    return owner_client, auth(token, pid)
