from datetime import UTC, datetime, timedelta

from app.db import set_now

MON_10AM_ET = datetime(2027, 1, 4, 15, 0, tzinfo=UTC)  # 2027-01-04 is a Monday


def _setup(tv, shows=(1, 2, 3), rule="round_robin", schedule=None):
    c, h = tv
    set_now(MON_10AM_ET)
    show_ids = []
    for sid in shows:
        show_ids.append(c.post("/v1/library", headers=h, json={"show_external": {"id": sid}}).json()["show"]["id"])
    body = {"name": "My Evening Channel", "rotation_rule": rule}
    if schedule:
        body["schedule"] = schedule
    ch = c.post("/v1/channels", headers=h, json=body).json()
    for sid in show_ids:
        ch = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": sid}).json()
    return c, h, ch


def _night(c, h, day_offset):
    """Slots of the block that starts at 20:00 ET on MON + day_offset."""
    start = datetime(2027, 1, 5, 1, 0, tzinfo=UTC) + timedelta(days=day_offset)
    g = _guide(c, h, start, start + timedelta(hours=4))
    return [s for s in g["slots"] if s["starts_at"] >= start.isoformat().replace("+00:00", "Z")]


def _guide(c, h, start, end):
    r = c.get("/v1/guide", params={"from": start.isoformat(), "to": end.isoformat()}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _label(s):
    return f"{s['item']['show']} S{s['item']['season']}E{s['item']['episode']}"


def test_spec_three_night_example(tv):
    """Night 1: S1E1 of each show. Watching advances each show independently (spec §3B)."""
    c, h, ch = _setup(tv)
    night1 = _night(c, h, 0)
    assert [_label(s) for s in night1] == ["Survivor S1E1", "The Waltons S1E1", "The Blacklist S1E1"]
    # Back to back with a 60 s transition: 20:00, 20:44 (43+1), 21:35 (50+1).
    assert night1[0]["starts_at"].startswith("2027-01-05T01:00")
    assert night1[1]["starts_at"].startswith("2027-01-05T01:44")
    assert night1[2]["starts_at"].startswith("2027-01-05T02:35")
    # Future nights are planned from today's cursors, so night 2 already shows E2.
    assert [_label(s) for s in _night(c, h, 1)] == ["Survivor S1E2", "The Waltons S1E2", "The Blacklist S1E2"]

    # It's 20:05 on night 1; the user watches all three (confirmed after each hand-off).
    set_now(datetime(2027, 1, 5, 1, 5, tzinfo=UTC))
    for slot in night1:
        sess = c.post("/v1/playback/sessions", headers=h, json={"item_id": slot["item"]["id"], "slot_id": slot["id"], "plan_type": "open_app"}).json()
        assert c.post(f"/v1/playback/sessions/{sess['session_id']}/outcome", headers=h, json={"outcome": "completed"}).status_code == 204
    # Tonight's lineup didn't shift while watching, and is now all completed.
    assert [s["state"] for s in _night(c, h, 0)] == ["completed"] * 3
    set_now(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    assert [_label(s) for s in _night(c, h, 1)] == ["Survivor S1E2", "The Waltons S1E2", "The Blacklist S1E2"]
    assert [_label(s) for s in _night(c, h, 2)] == ["Survivor S1E3", "The Waltons S1E3", "The Blacklist S1E3"]


def test_missed_night_replays(tv):
    c, h, ch = _setup(tv)
    # Nobody watched on night 1; the next morning the same episodes are scheduled for night 2.
    set_now(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    assert [_label(s) for s in _night(c, h, 1)] == ["Survivor S1E1", "The Waltons S1E1", "The Blacklist S1E1"]


def test_skip_advances_only_that_show_and_recalculates(tv):
    c, h, ch = _setup(tv)
    waltons = _night(c, h, 0)[1]
    r = c.post(f"/v1/slots/{waltons['id']}/skip", headers=h)
    assert r.status_code == 200
    # Before the block starts, the skip recalculates tonight too.
    assert [_label(s) for s in _night(c, h, 0)] == ["Survivor S1E1", "The Waltons S1E2", "The Blacklist S1E1"]
    # The skipped slot belonged to a block that hadn't started, so it was rebuilt (the skip lives in history).
    assert c.post(f"/v1/slots/{waltons['id']}/skip", headers=h).status_code == 404
    hist = c.get("/v1/history", headers=h).json()
    assert hist[0]["status"] == "skipped" and hist[0]["title"] == "The Waltons S1E1"


def test_skip_during_running_block_keeps_tonight(tv):
    c, h, ch = _setup(tv)
    set_now(datetime(2027, 1, 5, 1, 5, tzinfo=UTC))  # 20:05, block running
    waltons = _night(c, h, 0)[1]
    c.post(f"/v1/slots/{waltons['id']}/skip", headers=h)
    tonight = _night(c, h, 0)
    assert [(_label(s), s["state"]) for s in tonight] == [
        ("Survivor S1E1", "planned"), ("The Waltons S1E1", "skipped"), ("The Blacklist S1E1", "planned")]
    assert c.post(f"/v1/slots/{waltons['id']}/skip", headers=h).status_code == 409
    set_now(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    # Survivor and Blacklist weren't watched, so they replay; Waltons moved on.
    assert [_label(s) for s in _night(c, h, 1)] == ["Survivor S1E1", "The Waltons S1E2", "The Blacklist S1E1"]


def test_partial_outcome_keeps_episode(tv):
    c, h, ch = _setup(tv)
    set_now(datetime(2027, 1, 5, 1, 5, tzinfo=UTC))
    first = _night(c, h, 0)[0]
    sess = c.post("/v1/playback/sessions", headers=h, json={"item_id": first["item"]["id"], "slot_id": first["id"], "plan_type": "manual"}).json()
    home = c.get("/v1/home", headers=h).json()
    assert home["pending_confirmation"]["title"] == "Survivor S1E1"
    c.post(f"/v1/playback/sessions/{sess['session_id']}/outcome", headers=h, json={"outcome": "partial"})
    assert c.get("/v1/home", headers=h).json()["pending_confirmation"] is None
    set_now(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    assert _label(_night(c, h, 1)[0]) == "Survivor S1E1"


def test_block_rotation_and_duration_fill(tv):
    c, h, ch = _setup(tv, shows=(1, 2), rule="block")
    item_ids = [i["id"] for i in ch["items"]]
    for iid in item_ids:
        c.patch(f"/v1/channels/{ch['id']}/items/{iid}", headers=h, json={"block_size": 2})
    assert [_label(s) for s in _night(c, h, 0)] == ["Survivor S1E1", "Survivor S1E2", "The Waltons S1E1", "The Waltons S1E2"]
    # Two-hour block filled round robin: 43 + 50 = 93 min fits one more 43-min episode? 93+2 gaps... no: next 43 would end at 138 > 120.
    sched = ch["schedules"][0]
    c.patch(f"/v1/channels/{ch['id']}", headers=h, json={"rotation_rule": "fill_to_duration"})
    c.patch(f"/v1/schedules/{sched['id']}", headers=h, json={"block_duration_minutes": 120})
    assert [_label(s) for s in _night(c, h, 0)] == ["Survivor S1E1", "The Waltons S1E1"]


def test_reorder_pause_and_cursor_jump(tv):
    c, h, ch = _setup(tv)
    ids = [i["id"] for i in ch["items"]]
    ch = c.put(f"/v1/channels/{ch['id']}/items/order", headers=h, json={"item_ids": list(reversed(ids))}).json()
    assert [_label(s) for s in _night(c, h, 0)][0] == "The Blacklist S1E1"
    c.patch(f"/v1/channels/{ch['id']}/items/{ids[1]}", headers=h, json={"status": "paused"})
    assert [_label(s) for s in _night(c, h, 0)] == ["The Blacklist S1E1", "Survivor S1E1"]
    show = c.get("/v1/library", headers=h).json()
    surv = next(e for e in show if e["show"]["title"] == "Survivor")
    eps = c.get(f"/v1/shows/{surv['show']['id']}", headers=h).json()["seasons"][1]["episodes"]
    c.post(f"/v1/channels/{ch['id']}/items/{ids[0]}/cursor", headers=h, json={"episode_id": eps[0]["id"]})
    assert "Survivor S2E1" in [_label(s) for s in _night(c, h, 0)]


def test_weekly_days_and_pause_schedule(tv):
    # Weekends only (Sat=32, Sun=64); Monday's night has nothing.
    c, h, ch = _setup(tv, schedule={"kind": "weekly", "start_time_local": "19:30", "days_of_week": 96})
    assert _night(c, h, 0) == []
    sat = datetime(2027, 1, 10, 0, 30, tzinfo=UTC)  # Sat 19:30 ET
    g = _guide(c, h, sat, sat + timedelta(hours=3))
    assert _label(g["slots"][0]) == "Survivor S1E1"
    sched = ch["schedules"][0]
    c.post(f"/v1/schedules/{sched['id']}/pause", headers=h, json={})
    g = _guide(c, h, sat, sat + timedelta(hours=3))
    assert g["slots"] == []
    c.post(f"/v1/schedules/{sched['id']}/resume", headers=h)
    assert _guide(c, h, sat, sat + timedelta(hours=3))["slots"]


def test_watched_elsewhere_is_skipped(tv):
    c, h, ch = _setup(tv)
    surv = _night(c, h, 0)[0]
    c.post("/v1/history/mark", headers=h, json={"item_id": surv["item"]["id"], "status": "completed"})
    assert _label(_night(c, h, 0)[0]) == "Survivor S1E2"


def test_show_runs_out(tv):
    c, h, ch = _setup(tv, shows=(4,))  # 3 episodes
    labels = [_label(s) for d in range(5) for s in _night(c, h, d)]
    assert labels == ["Stranger Things S1E1", "Stranger Things S1E2", "Stranger Things S1E3"]


def test_home_and_playback_plans(tv):
    c, h, ch = _setup(tv, shows=(4, 1))
    home = c.get("/v1/home", headers=h).json()
    assert home["now"]["item"]["show"] == "Stranger Things"
    assert home["now"]["item"]["provider"] == "netflix"
    assert len(home["up_next"]) == 5 and home["channels"][0]["name"] == "My Evening Channel"
    ep_id = home["now"]["item"]["id"]
    android = c.get(f"/v1/playback/resolve?item_id={ep_id}&platform=android_tv", headers=h).json()
    assert [p["type"] for p in android["plans"]] == ["open_app", "manual"]
    assert android["plans"][0]["android_package"] == "com.netflix.ninja" and android["plans"][0]["verified"] is False
    roku = c.get(f"/v1/playback/resolve?item_id={ep_id}&platform=roku", headers=h).json()
    assert [p["type"] for p in roku["plans"]] == ["manual"]
    assert "Season 1, Episode 1" in roku["plans"][0]["instructions"]["text"]
    assert "can't open Netflix" in roku["capability_summary"]


def test_other_profiles_cannot_touch_channels(tv):
    c, h, ch = _setup(tv)
    other = c.post("/v1/profiles", headers={"Authorization": h["Authorization"]}, json={"name": "Kid"}).json()
    h2 = {**h, "X-Profile-Id": other["id"]}
    assert c.get(f"/v1/channels/{ch['id']}", headers=h2).status_code == 404
    slot = _night(c, h, 0)[0]
    assert c.post(f"/v1/slots/{slot['id']}/skip", headers=h2).status_code == 404
    assert c.get("/v1/home", headers=h2).json()["now"] is None


def test_reorder_during_running_block_changes_rest_of_tonight(tv):
    """Reordering mid-evening re-plans what hasn't started yet; what was watched stays put."""
    c, h, ch = _setup(tv)
    night1 = _night(c, h, 0)
    set_now(datetime(2027, 1, 5, 1, 5, tzinfo=UTC))  # 20:05, block running
    sess = c.post("/v1/playback/sessions", headers=h, json={"item_id": night1[0]["item"]["id"], "slot_id": night1[0]["id"], "plan_type": "open_app"}).json()
    c.post(f"/v1/playback/sessions/{sess['session_id']}/outcome", headers=h, json={"outcome": "completed"})
    ids = [i["id"] for i in ch["items"]]  # Survivor, Waltons, Blacklist
    r = c.put(f"/v1/channels/{ch['id']}/items/order", headers=h, json={"item_ids": [ids[2], ids[0], ids[1]]})
    assert r.status_code == 200
    tonight = _night(c, h, 0)
    assert [_label(s) for s in tonight] == ["Survivor S1E1", "The Blacklist S1E1", "The Waltons S1E1"]
    assert [s["state"] for s in tonight] == ["completed", "planned", "planned"]
    assert tonight[1]["starts_at"].startswith("2027-01-05T01:44")  # right after Survivor, same as before
    # Tomorrow follows the new order.
    assert [_label(s) for s in _night(c, h, 1)] == ["The Blacklist S1E2", "Survivor S1E2", "The Waltons S1E2"]


def test_reorder_during_running_block_before_anything_watched(tv):
    c, h, ch = _setup(tv)
    set_now(datetime(2027, 1, 5, 1, 5, tzinfo=UTC))
    _night(c, h, 0)
    ids = [i["id"] for i in ch["items"]]
    c.put(f"/v1/channels/{ch['id']}/items/order", headers=h, json={"item_ids": [ids[1], ids[0], ids[2]]})
    tonight = _night(c, h, 0)
    assert [_label(s) for s in tonight] == ["The Waltons S1E1", "Survivor S1E1", "The Blacklist S1E1"]
    assert tonight[0]["starts_at"].startswith("2027-01-05T01:00")


def test_anytime_channel_ignores_the_clock(tv):
    """An 'anytime' channel has no set time: the next program is always the next one in line, and nothing is
    dropped because time passed."""
    c, h = tv
    set_now(MON_10AM_ET)
    sids = [c.post("/v1/library", headers=h, json={"show_external": {"id": i}}).json()["show"]["id"] for i in (1, 2)]
    ch = c.post("/v1/channels", headers=h, json={"name": "Whenever", "schedule": {"kind": "anytime"}}).json()
    for sid in sids:
        ch = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": sid}).json()
    home = c.get("/v1/home", headers=h).json()
    assert home["now"]["item"]["show"] == "Survivor" and home["now"]["anytime"] is True
    assert [_label(s) for s in home["up_next"][:2]] == ["The Waltons S1E1", "Survivor S1E2"]

    # Two days later, nothing was watched: still Survivor S1E1 first (nothing was "missed").
    set_now(MON_10AM_ET + timedelta(days=2, hours=5))
    c.post(f"/v1/channels/{ch['id']}/items/order", headers=h)  # no-op request; lineup refreshes when stale
    home = c.get("/v1/home", headers=h).json()
    assert _label(home["now"]) == "Survivor S1E1"

    # Watch it: The Waltons is next, right away.
    now = home["now"]
    sess = c.post("/v1/playback/sessions", headers=h, json={"item_id": now["item"]["id"], "slot_id": now["id"], "plan_type": "open_app"}).json()
    c.post(f"/v1/playback/sessions/{sess['session_id']}/outcome", headers=h, json={"outcome": "completed"})
    assert _label(c.get("/v1/home", headers=h).json()["now"]) == "The Waltons S1E1"
    nxt = c.get("/v1/playback/next", params={"channel_id": ch["id"]}, headers=h).json()
    assert _label(nxt) == "The Waltons S1E1"


def test_switch_existing_channel_to_anytime(tv):
    c, h, ch = _setup(tv)
    sch = ch["schedules"][0]
    r = c.patch(f"/v1/schedules/{sch['id']}", headers=h, json={"kind": "anytime"})
    assert r.status_code == 200 and r.json()["kind"] == "anytime"
    assert _label(c.get("/v1/home", headers=h).json()["now"]) == "Survivor S1E1"
