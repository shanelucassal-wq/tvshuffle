def test_health(client):
    r = client.get("/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_branding_is_configurable(client):
    b = client.get("/v1/branding").json()
    assert b["name"] == "TVShuffle"
    assert set(b["colors"]) >= {"primary", "background"}


def test_error_envelope_on_unknown_route(client):
    r = client.get("/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_unauthenticated_requests_are_rejected(client):
    for path in ("/v1/me", "/v1/profiles", "/v1/providers"):
        r = client.get(path)
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "unauthorized"
