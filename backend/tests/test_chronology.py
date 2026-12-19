"""Phase 4: franchise chronology, crossovers, story order, corrections and franchise channels."""

from app.db import set_now
from app.models import Episode, Show
from app.services import chronology
from tests.test_engine import MON_10AM_ET


def _add(c, h, *tvmaze_ids):
    out = {}
    for t in tvmaze_ids:
        s = c.post("/v1/library", headers=h, json={"show_external": {"id": t}}).json()["show"]
        out[s["title"]] = s["id"]
    return out


def _ep(db, show_id, s, e):
    from sqlalchemy import select
    return db.scalar(select(Episode).where(Episode.show_id == show_id, Episode.season_number == s, Episode.episode_number == e))


def _labels(order):
    return [f"{o['episode']['show']} {o['episode']['episode']}" for o in order]


def _franchise(c, h, shows):
    r = c.post("/v1/franchises", headers=h, json={"name": "City", "show_ids": [shows["City Fire"], shows["City Med"], shows["City Police"]]})
    assert r.status_code == 201, r.text
    return r.json()


def test_franchise_air_order_interleaves_by_broadcast_time(tv):
    c, h = tv
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    assert f["episode_count"] == 12
    order = c.get(f"/v1/franchises/{f['id']}/order", headers=h).json()
    assert _labels(order)[:6] == ["City Fire 1", "City Med 1", "City Police 1", "City Fire 2", "City Med 2", "City Police 2"]
    assert all(o["confidence"] == "confirmed" for o in order)


def test_crossover_parts_stay_together_in_part_order(tv, db):
    c, h = tv
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    # A three-part crossover told Police -> Fire -> Med, across two nights (night 2 Police, night 3 Fire + Med).
    parts = [_ep(db, shows["City Police"], 1, 2), _ep(db, shows["City Fire"], 1, 3), _ep(db, shows["City Med"], 1, 3)]
    chronology.create_crossover(db, "Big Fire", [p.id for p in parts], f["id"], confidence="confirmed", source_ref="test")
    db.commit()
    order = _labels(c.get(f"/v1/franchises/{f['id']}/order", headers=h).json())
    i = order.index("City Police 2")
    assert order[i:i + 3] == ["City Police 2", "City Fire 3", "City Med 3"]
    assert order.count("City Fire 3") == 1 and len(order) == 12
    assert chronology.validate(db, f["id"]) == []


def test_single_show_channel_pulls_in_required_crossover_parts(tv, db):
    c, h = tv
    set_now(MON_10AM_ET)
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    parts = [_ep(db, shows["City Fire"], 1, 2), _ep(db, shows["City Med"], 1, 2)]
    chronology.create_crossover(db, "Two-parter", [p.id for p in parts], f["id"])
    db.commit()
    ch = c.post("/v1/channels", headers=h, json={"name": "Fire only", "schedule": {"start_time_local": "20:00", "kind": "continuous"}}).json()
    ch = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": shows["City Fire"]}).json()
    slots = c.get("/v1/guide", headers=h).json()["slots"]
    labels = [f"{s['item']['show']} {s['item']['episode']}" for s in slots][:5]
    assert labels == ["City Fire 1", "City Fire 2", "City Med 2", "City Fire 3", "City Fire 4"]


def test_franchise_channel_plays_across_shows_and_advances_one_cursor(tv, db):
    c, h = tv
    set_now(MON_10AM_ET)
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    ch = c.post("/v1/channels", headers=h, json={"name": "City nights"}).json()
    r = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_type": "franchise", "source_id": f["id"], "chronology_mode": "franchise"})
    assert r.status_code == 201, r.text
    item = r.json()["items"][0]
    assert item["title"] == "City (franchise)" and item["next_episode"]["show"] == "City Fire"
    # Watching City Fire 1 elsewhere (marked watched) moves the franchise on to City Med 1.
    ep = _ep(db, shows["City Fire"], 1, 1)
    assert c.post("/v1/history/mark", headers=h, json={"item_id": ep.id, "status": "completed"}).status_code in (200, 201, 204)
    item = c.get(f"/v1/channels/{ch['id']}", headers=h).json()["items"][0]
    assert item["next_episode"]["show"] == "City Med" and item["next_episode"]["episode"] == 1


def test_story_order_and_corrections(tv, db):
    c, h = tv
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    ordering, unmatched = chronology.import_story(db, "franchise", f["id"],
                                                  "City Med S01E01\nCity Fire S01E01\nNot A Show S01E01\n", "fan wiki", "likely")
    db.commit()
    assert unmatched == ["Not A Show S01E01"]
    story = c.get(f"/v1/franchises/{f['id']}/order", params={"mode": "story"}, headers=h).json()
    assert _labels(story)[:4] == ["City Med 1", "City Fire 1", "City Police 1", "City Fire 2"]
    assert story[0]["confidence"] == "likely"
    # Air order is untouched by the story ordering.
    assert _labels(c.get(f"/v1/franchises/{f['id']}/order", headers=h).json())[0] == "City Fire 1"
    # A correction: City Police 1 first, in every mode.
    chronology.move(db, "franchise", f["id"], _ep(db, shows["City Police"], 1, 1).id, None, "aired early in my area")
    db.commit()
    order = c.get(f"/v1/franchises/{f['id']}/order", headers=h).json()
    assert _labels(order)[0] == "City Police 1" and order[0]["note"] == "aired early in my area"


def test_suggested_crossovers_are_same_night_groups(tv, db):
    c, h = tv
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    groups = chronology.suggest_crossovers(db, f["id"])
    assert len(groups) == 4 and [db.get(Show, e.show_id).title for e in groups[0]] == ["City Fire", "City Med", "City Police"]


def test_existing_show_channels_unchanged_without_chronology_data(tv):
    """Regression guard: with no crossovers, story orders or corrections, a show plays in broadcast order."""
    c, h = tv
    set_now(MON_10AM_ET)
    shows = _add(c, h, 1)
    ch = c.post("/v1/channels", headers=h, json={"name": "S", "schedule": {"start_time_local": "20:00", "kind": "continuous"}}).json()
    c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": shows["Survivor"]})
    slots = c.get("/v1/guide", headers=h).json()["slots"]
    assert [(s["item"]["season"], s["item"]["episode"]) for s in slots][:5] == [(1, 1), (1, 2), (1, 3), (1, 4), (2, 1)]


def test_admin_franchise_pages(tv, db):
    c, h = tv
    shows = _add(c, h, 5, 6, 7)
    assert "City Fire" in c.get("/admin/franchises").text
    r = c.post("/admin/franchises", data={"name": "City", "show_id": [shows["City Fire"], shows["City Med"]]}, follow_redirects=False)
    fid = r.headers["location"].split("/admin/franchises/")[1].split("?")[0]
    page = c.get(f"/admin/franchises/{fid}")
    assert page.status_code == 200 and "Nights when these shows aired back to back" in page.text
    # Add the third show, then a crossover typed as lines, a story order and a move.
    c.post(f"/admin/franchises/{fid}/members", data={"show_id": shows["City Police"], "action": "add"})
    r = c.post(f"/admin/franchises/{fid}/crossover", data={"name": "Big Fire", "lines": "City Police S01E02\nCity Fire S01E03",
                                                         "confidence": "confirmed", "source": "test"}, follow_redirects=False)
    assert "Crossover%20saved" in r.headers["location"]
    r = c.post(f"/admin/franchises/{fid}/crossover", data={"name": "Bad", "lines": "Nope S01E01"}, follow_redirects=False)
    assert "err=" in r.headers["location"]
    c.post(f"/admin/franchises/{fid}/story", data={"lines": "City Med S01E01\nCity Fire S01E01", "source": "wiki"})
    order = c.get(f"/v1/franchises/{fid}/order", params={"mode": "story"}, headers=h).json()
    assert _labels(order)[:2] == ["City Med 1", "City Fire 1"]
    police1 = _ep(db, shows["City Police"], 1, 1)
    c.post(f"/admin/franchises/{fid}/move", data={"episode_id": police1.id, "after_id": ""})
    assert _labels(c.get(f"/v1/franchises/{fid}/order", headers=h).json())[0] == "City Police 1"
    c.post(f"/admin/franchises/{fid}/corrections/clear")
    assert _labels(c.get(f"/v1/franchises/{fid}/order", headers=h).json())[0] == "City Fire 1"
    page = c.get(f"/admin/franchises/{fid}?mode=story").text
    assert "Big Fire" in page and "crossover: Big Fire" in page
    c.post(f"/admin/franchises/{fid}/delete")
    assert c.get(f"/v1/franchises/{fid}", headers=h).status_code == 404


def test_admin_start_from_episode(tv, db):
    c, h = tv
    set_now(MON_10AM_ET)
    shows = _add(c, h, 5, 6, 7)
    f = _franchise(c, h, shows)
    ch = c.post("/v1/channels", headers=h, json={"name": "City nights"}).json()
    item = c.post(f"/v1/channels/{ch['id']}/items", headers=h,
                  json={"source_type": "franchise", "source_id": f["id"], "chronology_mode": "franchise"}).json()["items"][0]
    page = c.get("/admin/channels")
    assert page.status_code == 200 and "City nights" in page.text and "City Fire S01E01" in page.text
    url = f"/admin/channels/{ch['id']}/items/{item['id']}/start"
    r = c.post(url, data={"episode": "city med s1e2"}, follow_redirects=False)
    assert "next%20up" in r.headers["location"], r.headers["location"]
    nxt = c.get(f"/v1/channels/{ch['id']}", headers=h).json()["items"][0]["next_episode"]
    assert nxt["show"] == "City Med" and nxt["episode"] == 2
    r = c.post(url, data={"episode": "S9E9"}, follow_redirects=False)
    assert "err=" in r.headers["location"]
