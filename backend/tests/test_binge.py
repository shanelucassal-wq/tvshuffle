"""Binge mode: one show back to back, then the regular schedule carries on from the next unwatched episode."""

from app.db import set_now
from tests.test_chronology import _add, _ep, _franchise
from tests.test_engine import MON_10AM_ET


def _mark(c, h, ep):
    assert c.post("/v1/history/mark", headers=h, json={"item_id": ep.id, "status": "completed"}).status_code in (200, 201, 204)


def test_binge_then_back_to_schedule(tv, db):
    c, h = tv
    set_now(MON_10AM_ET)
    sid = _add(c, h, 3)["The Blacklist"]
    ch = c.post("/v1/channels", headers=h, json={"name": "Evening"}).json()
    c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": sid})
    _mark(c, h, _ep(db, sid, 1, 1))

    r = c.post("/v1/binge", headers=h, json={"source_id": sid})
    assert r.status_code == 201, r.text
    assert r.json()["title"] == "The Blacklist"
    home = c.get("/v1/home", headers=h).json()
    assert home["now"]["binge"] is True and home["now"]["item"]["episode"] == 2
    assert [s["item"]["episode"] for s in home["up_next"][:3]] == [3, 4, 5]
    assert all(x["name"] != "Binge: The Blacklist" for x in c.get("/v1/channels", headers=h).json())
    assert all(x["name"] != "Binge: The Blacklist" for x in home["channels"])

    _mark(c, h, _ep(db, sid, 1, 2))
    _mark(c, h, _ep(db, sid, 1, 3))
    home = c.get("/v1/home", headers=h).json()
    assert home["now"]["binge"] and home["now"]["item"]["episode"] == 4

    assert c.delete("/v1/binge", headers=h).json()["active"] is False
    assert c.get("/v1/binge", headers=h).json()["active"] is False
    regular = c.get(f"/v1/channels/{ch['id']}", headers=h).json()["items"][0]
    assert regular["next_episode"]["episode"] == 4
    home = c.get("/v1/home", headers=h).json()
    assert home["now"] is None or home["now"]["binge"] is False


def test_binge_starts_where_the_channel_was_moved_to(tv, db):
    c, h = tv
    set_now(MON_10AM_ET)
    sid = _add(c, h, 3)["The Blacklist"]
    ch = c.post("/v1/channels", headers=h, json={"name": "Evening"}).json()
    item = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": sid}).json()["items"][0]
    c.post(f"/v1/channels/{ch['id']}/items/{item['id']}/cursor", headers=h, json={"episode_id": _ep(db, sid, 1, 3).id})
    c.post("/v1/binge", headers=h, json={"source_id": sid})
    assert c.get("/v1/home", headers=h).json()["now"]["item"]["episode"] == 3


def test_binge_a_franchise_and_switch_binges(tv, db):
    c, h = tv
    set_now(MON_10AM_ET)
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    r = c.post("/v1/binge", headers=h, json={"source_type": "franchise", "source_id": f["id"]})
    assert r.status_code == 201, r.text
    home = c.get("/v1/home", headers=h).json()
    assert home["now"]["item"]["show"] == "City Fire" and home["up_next"][0]["item"]["show"] == "City Med"
    c.post("/v1/binge", headers=h, json={"source_id": shows["City Med"]})
    assert c.get("/v1/binge", headers=h).json()["title"] == "City Med"  # only one binge at a time
    assert c.post("/v1/binge", headers=h, json={"source_id": "nope"}).status_code == 422
