from tests.conftest import auth, pair_device


def test_provider_capabilities_are_data(owner_client):
    token, _ = pair_device(owner_client)
    roku = {p["slug"]: p for p in owner_client.get("/v1/providers?platform=roku", headers=auth(token)).json()}
    android = {p["slug"]: p for p in owner_client.get("/v1/providers?platform=android_tv", headers=auth(token)).json()}
    assert {"netflix", "youtube", "youtube_tv", "paramount_plus", "espn"} <= roku.keys()
    # Roku forbids launching other apps.
    assert all(p["capabilities"][0]["deep_link"] == "policy_no" for p in roku.values())
    assert roku["youtube"]["capabilities"][0]["direct_playback"] == "no"
    # YouTube plays inside TVShuffle on Android TV; paid providers do not.
    assert android["youtube"]["capabilities"][0]["direct_playback"] == "yes"
    assert android["netflix"]["capabilities"][0]["playback_status"] == "no"
    assert "confirm" in android["netflix"]["summary"]
    # Nothing is marked verified until it is tested on a real device.
    assert all(c["verified_on_device_at"] is None for p in android.values() for c in p["capabilities"])


def test_declared_subscriptions(owner_client):
    token, _ = pair_device(owner_client)
    pid = owner_client.get("/v1/profiles", headers=auth(token)).json()[0]["id"]
    url = f"/v1/profiles/{pid}/providers"
    r = owner_client.put(url, headers=auth(token), json={"provider_slugs": ["netflix", "hulu", "youtube"]})
    assert r.json()["provider_slugs"] == ["hulu", "netflix", "youtube"]
    r = owner_client.put(url, headers=auth(token), json={"provider_slugs": ["netflix"]})
    assert r.json()["provider_slugs"] == ["netflix"]
    bad = owner_client.put(url, headers=auth(token), json={"provider_slugs": ["notreal"]})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "unknown_provider"


def test_seed_is_idempotent(db):
    from app.services.seed import seed_providers

    seed_providers(db)
    assert seed_providers(db) == 0
