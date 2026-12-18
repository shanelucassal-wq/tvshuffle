def test_search_suggests_provider(tv):
    c, h = tv
    r = c.get("/v1/catalog/search?q=stranger", headers=h).json()
    assert r["results"][0]["title"] == "Stranger Things"
    assert r["results"][0]["suggested_provider"] == "netflix"
    assert "TVmaze" in r["attribution"]
    surv = c.get("/v1/catalog/search?q=survivor", headers=h).json()["results"][0]
    assert surv["suggested_provider"] == "paramount_plus"  # CBS network hint


def test_add_show_imports_episodes_and_tracks_next(tv):
    c, h = tv
    r = c.post("/v1/library", headers=h, json={"show_external": {"id": 1}})
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["show"]["title"] == "Survivor" and e["show"]["episode_count"] == 8
    assert e["show"]["overview"] == "Survivor & friends."
    assert e["preferred_provider"] == "paramount_plus"
    assert (e["next_episode"]["season"], e["next_episode"]["episode"]) == (1, 1)
    detail = c.get(f"/v1/shows/{e['show']['id']}", headers=h).json()
    assert [s["season"] for s in detail["seasons"]] == [1, 2]
    assert any(ep["is_special"] for ep in detail["seasons"][0]["episodes"])  # specials listed, not scheduled
    first = detail["seasons"][0]["episodes"][0]
    assert c.post("/v1/history/mark", headers=h, json={"item_id": first["id"], "status": "completed"}).status_code == 204
    again = c.get("/v1/library", headers=h).json()[0]
    assert again["watched_count"] == 1 and again["next_episode"]["episode"] == 2
    # Re-adding is idempotent; search shows it as in the library.
    assert c.post("/v1/library", headers=h, json={"show_external": {"id": 1}}).status_code == 201
    assert len(c.get("/v1/library", headers=h).json()) == 1
    assert c.get("/v1/catalog/search?q=survivor", headers=h).json()["results"][0]["in_library"] is True


def test_change_provider_and_remove(tv):
    c, h = tv
    e = c.post("/v1/library", headers=h, json={"show_external": {"id": 3}, "preferred_provider": "netflix"}).json()
    assert e["preferred_provider"] == "netflix"
    e = c.patch(f"/v1/library/{e['id']}", headers=h, json={"preferred_provider": "peacock"}).json()
    assert e["preferred_provider"] == "peacock"
    assert c.patch(f"/v1/library/{e['id']}", headers=h, json={"preferred_provider": "nope"}).status_code == 422
    assert c.delete(f"/v1/library/{e['id']}", headers=h).status_code == 204
    assert c.get("/v1/library", headers=h).json() == []


def test_mark_up_to_and_unwatched(tv):
    c, h = tv
    e = c.post("/v1/library", headers=h, json={"show_external": {"id": 2}}).json()
    eps = c.get(f"/v1/shows/{e['show']['id']}", headers=h).json()["seasons"][0]["episodes"]
    c.post("/v1/history/mark-up-to", headers=h, json={"episode_id": eps[2]["id"]})
    entry = c.get("/v1/library", headers=h).json()[0]
    assert entry["watched_count"] == 3 and entry["next_episode"]["episode"] == 4
    c.post("/v1/history/mark", headers=h, json={"item_id": eps[1]["id"], "status": "unwatched"})
    assert c.get("/v1/library", headers=h).json()[0]["next_episode"]["episode"] == 2
    hist = c.get("/v1/history", headers=h).json()
    assert hist and hist[0]["title"].startswith("The Waltons")


def test_metadata_outage_is_reported(tv, monkeypatch):
    import httpx

    from app.services import tvmaze

    def boom(_):
        raise httpx.ConnectError("down")

    tvmaze.set_client(httpx.Client(base_url="https://api.tvmaze.com", transport=httpx.MockTransport(boom)))
    c, h = tv
    r = c.get("/v1/catalog/search?q=x", headers=h)
    assert r.status_code == 502 and r.json()["error"]["code"] == "metadata_unavailable"
