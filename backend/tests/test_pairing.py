from datetime import timedelta

from app.db import utcnow
from app.models import PairingCode
from tests.conftest import OWNER, auth, pair_device


def test_full_pairing_flow(owner_client):
    token, device_id = pair_device(owner_client, platform="roku", model="Roku Ultra")
    me = owner_client.get("/v1/me", headers=auth(token)).json()
    assert me["device"]["id"] == device_id
    assert me["device"]["platform"] == "roku"
    assert [p["name"] for p in me["profiles"]] == ["Main"]


def test_poll_requires_secret(client):
    start = client.post("/v1/devices/pair/start", json={"platform": "android_tv"}).json()
    r = client.get(f"/v1/devices/pair/{start['pairing_id']}", headers={"X-Poll-Secret": "wrong"})
    assert r.status_code == 404
    ok = client.get(f"/v1/devices/pair/{start['pairing_id']}", headers={"X-Poll-Secret": start["poll_secret"]})
    assert ok.json()["status"] == "pending"


def test_token_is_issued_only_once(owner_client):
    start = owner_client.post("/v1/devices/pair/start", json={"platform": "google_tv"}).json()
    owner_client.post("/v1/devices/pair/approve", json={"code": start["code"].lower()})
    h = {"X-Poll-Secret": start["poll_secret"]}
    first = owner_client.get(f"/v1/devices/pair/{start['pairing_id']}", headers=h).json()
    second = owner_client.get(f"/v1/devices/pair/{start['pairing_id']}", headers=h).json()
    assert first["status"] == "approved" and first["device_token"]
    assert second == {"status": "consumed"}


def test_approve_requires_owner_session(client):
    start = client.post("/v1/devices/pair/start", json={"platform": "android_tv"}).json()
    r = client.post("/v1/devices/pair/approve", json={"code": start["code"]})
    assert r.status_code == 401


def test_expired_code_cannot_be_approved(owner_client, db):
    start = owner_client.post("/v1/devices/pair/start", json={"platform": "android_tv"}).json()
    row = db.get(PairingCode, start["pairing_id"])
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert owner_client.post("/v1/devices/pair/approve", json={"code": start["code"]}).status_code == 404
    poll = owner_client.get(f"/v1/devices/pair/{start['pairing_id']}", headers={"X-Poll-Secret": start["poll_secret"]})
    assert poll.json()["status"] == "expired"


def test_revoked_device_loses_access(owner_client):
    token_a, _ = pair_device(owner_client)
    token_b, id_b = pair_device(owner_client, platform="roku")
    assert owner_client.delete(f"/v1/devices/{id_b}", headers=auth(token_a)).status_code == 204
    assert owner_client.get("/v1/me", headers=auth(token_b)).status_code == 401
    assert owner_client.get("/v1/me", headers=auth(token_a)).status_code == 200


def test_admin_setup_only_once_and_login(client):
    assert client.post("/admin/setup", data=OWNER, follow_redirects=False).status_code == 303
    again = client.post("/admin/setup", data={**OWNER, "email": "x@example.com"}, follow_redirects=False)
    assert again.headers["location"] == "/admin/login"
    client.cookies.clear()
    bad = client.post("/admin/login", data={"email": OWNER["email"], "password": "nope"})
    assert "incorrect" in bad.text
    good = client.post("/admin/login", data={"email": OWNER["email"], "password": OWNER["password"]}, follow_redirects=False)
    assert good.status_code == 303 and "tvs_admin" in good.cookies


def test_admin_dashboard_approves_by_form(owner_client):
    start = owner_client.post("/v1/devices/pair/start", json={"platform": "roku", "model": "Roku Express"}).json()
    page = owner_client.get("/admin")
    assert start["code"] in page.text
    r = owner_client.post("/admin/pair", data={"code": start["code"], "name": "Bedroom"}, follow_redirects=False)
    assert r.status_code == 303
    assert "Bedroom" in owner_client.get("/admin").text
