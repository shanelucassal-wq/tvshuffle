from datetime import UTC, datetime

import pytest

from app.db import set_now
from app.services import youtube as yt
from tests.fake_youtube import State, make_client

CLIENT = {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "shh-secret"}


@pytest.fixture
def g():
    state = State()
    yt.set_client(make_client(state))
    yield state
    yt.set_client(None)


def connect(client, h, g):
    client.post("/admin/youtube", data=CLIENT, follow_redirects=False)
    start = client.post("/v1/youtube/sign-in", headers=h).json()
    assert start["user_code"] == "ABCD-EFGH"
    assert client.post("/v1/youtube/sign-in/poll", headers=h).json()["status"] == "pending"
    g.approved = True
    assert client.post("/v1/youtube/sign-in/poll", headers=h).json()["status"] == "connected"


def test_not_configured_until_admin_saves_client(tv, g):
    client, h = tv
    st = client.get("/v1/youtube/status", headers=h).json()
    assert st == {**st, "configured": False, "connected": False}
    r = client.post("/v1/youtube/sign-in", headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "youtube_not_configured"
    bad = client.post("/admin/youtube", data={"client_id": "nope", "client_secret": "x"}, follow_redirects=False)
    assert "err=" in bad.headers["location"]
    client.post("/admin/youtube", data=CLIENT, follow_redirects=False)
    assert client.get("/v1/youtube/status", headers=h).json()["configured"] is True


def test_client_secret_and_refresh_token_are_encrypted_at_rest(tv, g, db):
    from app.models import AppSetting, StoredSecret

    client, h = tv
    connect(client, h, g)
    rows = {r.key: r.value for r in db.query(AppSetting)}
    assert "shh-secret" not in rows["youtube_client_secret"]
    secrets = [s.ciphertext for s in db.query(StoredSecret)]
    assert secrets and all("ref-1" not in c for c in secrets)
    assert client.get("/v1/youtube/status", headers=h).json()["connected"] is True


def test_denied_sign_in(tv, g):
    client, h = tv
    client.post("/admin/youtube", data=CLIENT, follow_redirects=False)
    client.post("/v1/youtube/sign-in", headers=h)
    g.denied = True
    assert client.post("/v1/youtube/sign-in/poll", headers=h).json()["status"] == "denied"


def test_subscriptions_follow_and_queue_rules(tv, g):
    client, h = tv
    connect(client, h, g)
    subs = client.get("/v1/youtube/subscriptions", headers=h).json()
    assert [s["title"] for s in subs] == ["Science Channel", "Cooking Channel"]
    assert not any(s["followed"] for s in subs)
    sci = client.post("/v1/youtube/follows", json={"youtube_id": subs[0]["youtube_id"]}, headers=h).json()
    cook = client.post("/v1/youtube/follows", json={"handle": "cooking"}, headers=h).json()
    # Shorts, live and non-embeddable videos are left out by default.
    assert sci["queued"] == 2 and cook["queued"] == 2
    q = client.get("/v1/youtube/queue", headers=h).json()
    assert [v["title"] for v in q] == ["Sci new", "Cook new", "Sci old", "Cook old"]  # rotate, newest first
    q = client.get("/v1/youtube/queue?mode=newest", headers=h).json()
    assert [v["title"] for v in q] == ["Cook new", "Sci new", "Cook old", "Sci old"]
    client.patch(f"/v1/youtube/follows/{sci['id']}", json={"exclude_shorts": False, "sort_order": "oldest"}, headers=h)
    q = client.get("/v1/youtube/queue?mode=priority", headers=h).json()
    assert [v["title"] for v in q] == ["Sci old", "Sci new", "Sci short", "Cook new", "Cook old"]
    client.patch(f"/v1/youtube/follows/{cook['id']}", json={"max_videos": 1}, headers=h)
    q = client.get("/v1/youtube/queue?mode=priority", headers=h).json()
    assert [v["title"] for v in q][-1] == "Cook new" and len(q) == 4


def test_watched_and_skipped_videos_leave_the_queue(tv, g):
    client, h = tv
    connect(client, h, g)
    client.post("/v1/youtube/follows", json={"handle": "science"}, headers=h)
    q = client.get("/v1/youtube/queue", headers=h).json()
    first, second = q[0], q[1]
    client.post(f"/v1/youtube/videos/{first['id']}/progress", json={"status": "started"}, headers=h)
    assert client.get("/v1/youtube/queue", headers=h).json()[0]["status"] == "started"
    client.post(f"/v1/youtube/videos/{first['id']}/progress", json={"status": "completed"}, headers=h)
    client.post(f"/v1/youtube/videos/{second['id']}/progress", json={"status": "skipped"}, headers=h)
    assert client.get("/v1/youtube/queue", headers=h).json() == []
    hist = client.get("/v1/history", headers=h).json()
    assert {x["title"] for x in hist} == {"Sci new", "Sci old"}
    client.post(f"/v1/youtube/videos/{second['id']}/progress", json={"status": "unwatched"}, headers=h)
    assert len(client.get("/v1/youtube/queue", headers=h).json()) == 1


def test_youtube_in_a_channel_plays_in_app_and_auto_advances(tv, g):
    client, h = tv
    set_now(datetime(2026, 12, 18, 18, 0, tzinfo=UTC))  # 1 PM New York
    connect(client, h, g)
    f = client.post("/v1/youtube/follows", json={"handle": "science"}, headers=h).json()
    client.post("/v1/library", json={"show_external": {"id": 1}}, headers=h)
    show_id = client.get("/v1/library", headers=h).json()[0]["show"]["id"]
    ch = client.post("/v1/channels", json={"name": "Evening"}, headers=h).json()
    client.post(f"/v1/channels/{ch['id']}/items", json={"source_id": show_id}, headers=h)
    ch = client.post(f"/v1/channels/{ch['id']}/items", json={"source_type": "youtube_channel", "source_id": f["channel"]["id"]}, headers=h).json()
    yt_item = ch["items"][1]
    assert yt_item["title"] == "Science Channel (YouTube)" and yt_item["next_video_title"] == "Sci new"
    slots = client.get("/v1/guide", headers=h).json()["slots"]
    assert [s["item"]["type"] for s in slots[:2]] == ["episode", "youtube_video"]
    v = slots[1]
    assert v["item"]["youtube_video_id"] == "sci00000002" and v["item"]["runtime_minutes"] == 20
    assert v["item"]["season"] is None and v["item"]["show"] == "Science Channel"

    plan = client.get("/v1/playback/resolve", params={"item_id": v["item"]["id"], "platform": "android_tv"}, headers=h).json()
    assert plan["plans"][0] == {**plan["plans"][0], "type": "in_app", "youtube_video_id": "sci00000002"}
    roku = client.get("/v1/playback/resolve", params={"item_id": v["item"]["id"], "platform": "roku"}, headers=h).json()
    assert [p["type"] for p in roku["plans"]] == ["manual"]

    sess = client.post("/v1/playback/sessions", json={"item_id": v["item"]["id"], "slot_id": v["id"], "plan_type": "in_app"}, headers=h).json()
    assert client.get("/v1/home", headers=h).json()["pending_confirmation"] is None  # in-app needs no question
    r = client.post(f"/v1/playback/sessions/{sess['session_id']}/outcome", json={"outcome": "completed", "reported_by": "player"}, headers=h)
    assert r.status_code == 204
    hist = client.get("/v1/history", headers=h).json()
    done = [x for x in hist if x["status"] == "completed"]
    assert len(done) == 1 and done[0]["source"] == "player_reported" and done[0]["title"] == "Sci new"
    # The next YouTube slot is the next unwatched video; the show's cursor didn't move.
    slots = client.get("/v1/guide", headers=h).json()["slots"]
    assert slots[1]["item"]["title"] == "Sci old"
    assert slots[0]["item"]["episode"] == 1
    nxt = client.get("/v1/playback/next", params={"channel_id": ch["id"]}, headers=h).json()
    assert nxt["item"]["type"] == "episode"

    # Skipping a YouTube slot leaves that video out from then on.
    sk = client.post(f"/v1/slots/{slots[1]['id']}/skip", headers=h)
    assert sk.status_code == 200
    ch2 = client.get(f"/v1/channels/{ch['id']}", headers=h).json()
    assert ch2["items"][1]["finished"] is True and ch2["items"][1]["next_video_title"] is None


def test_unfollow_removes_channel_items_and_disconnect_revokes(tv, g):
    client, h = tv
    connect(client, h, g)
    f = client.post("/v1/youtube/follows", json={"handle": "cooking"}, headers=h).json()
    ch = client.post("/v1/channels", json={"name": "YT"}, headers=h).json()
    r = client.post(f"/v1/channels/{ch['id']}/items", json={"source_type": "youtube_channel", "source_id": "nope"}, headers=h)
    assert r.status_code == 422
    client.post(f"/v1/channels/{ch['id']}/items", json={"source_type": "youtube_channel", "source_id": f["channel"]["id"]}, headers=h)
    assert client.delete(f"/v1/youtube/follows/{f['id']}", headers=h).status_code == 204
    assert client.get(f"/v1/channels/{ch['id']}", headers=h).json()["items"] == []
    assert client.post("/v1/youtube/disconnect", headers=h).status_code == 204
    assert g.revoked == ["ref-1"]
    assert client.get("/v1/youtube/status", headers=h).json()["connected"] is False
    r = client.get("/v1/youtube/subscriptions", headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "youtube_not_connected"


def test_access_token_refreshes_after_restart(tv, g):
    client, h = tv
    connect(client, h, g)
    yt._access.clear()  # as if the server restarted
    assert len(client.get("/v1/youtube/subscriptions", headers=h).json()) == 2


def test_parse_duration():
    assert yt.parse_duration("PT1H2M3S") == 3723
    assert yt.parse_duration("PT45S") == 45
    assert yt.parse_duration("P1DT1S") == 86401
    assert yt.parse_duration(None) is None
