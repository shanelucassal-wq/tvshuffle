from tests.conftest import auth, pair_device


def _setup(owner_client):
    token, _ = pair_device(owner_client)
    main = owner_client.get("/v1/profiles", headers=auth(token)).json()[0]
    return token, main


def test_create_update_delete_profile(owner_client):
    token, main = _setup(owner_client)
    r = owner_client.post("/v1/profiles", headers=auth(token), json={"name": "Kids", "is_kids": True, "pin": "1234"})
    assert r.status_code == 201
    kids = r.json()
    assert kids["has_pin"] and kids["is_kids"]
    upd = owner_client.patch(f"/v1/profiles/{kids['id']}", headers=auth(token), json={"name": "Kiddos", "pin": ""}).json()
    assert upd["name"] == "Kiddos" and upd["has_pin"] is False
    assert owner_client.delete(f"/v1/profiles/{kids['id']}", headers=auth(token)).status_code == 204
    assert [p["id"] for p in owner_client.get("/v1/profiles", headers=auth(token)).json()] == [main["id"]]


def test_cannot_delete_last_profile(owner_client):
    token, main = _setup(owner_client)
    r = owner_client.delete(f"/v1/profiles/{main['id']}", headers=auth(token))
    assert r.status_code == 409


def test_pin_unlock(owner_client):
    token, _ = _setup(owner_client)
    p = owner_client.post("/v1/profiles", headers=auth(token), json={"name": "Locked", "pin": "4321"}).json()
    assert owner_client.post(f"/v1/profiles/{p['id']}/unlock", headers=auth(token), json={"pin": "0000"}).status_code == 403
    assert owner_client.post(f"/v1/profiles/{p['id']}/unlock", headers=auth(token), json={"pin": "4321"}).json() == {"unlocked": True}


def test_preferences_merge(owner_client):
    token, main = _setup(owner_client)
    url = f"/v1/profiles/{main['id']}/preferences"
    owner_client.put(url, headers=auth(token), json={"values": {"theme": "dark", "autoplay": True}})
    r = owner_client.put(url, headers=auth(token), json={"values": {"theme": None, "start_time": "20:00"}}).json()
    assert r["values"] == {"autoplay": True, "start_time": "20:00"}


def test_profiles_are_isolated_between_accounts(owner_client, db):
    """A device can never read or change another account's profile."""
    from app.models import Profile, User

    token, _ = _setup(owner_client)
    other = User(email="other@example.com", display_name="Other", password_hash="x")
    db.add(other)
    db.flush()
    foreign = Profile(user_id=other.id, name="Theirs")
    db.add(foreign)
    db.commit()
    for method, path, body in (
        ("patch", f"/v1/profiles/{foreign.id}", {"name": "hacked"}),
        ("delete", f"/v1/profiles/{foreign.id}", None),
        ("get", f"/v1/profiles/{foreign.id}/preferences", None),
        ("get", f"/v1/profiles/{foreign.id}/providers", None),
    ):
        kwargs = {"headers": auth(token)}
        if body is not None:
            kwargs["json"] = body
        assert getattr(owner_client, method)(path, **kwargs).status_code == 404
