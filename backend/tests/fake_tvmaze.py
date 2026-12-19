"""An in-memory TVmaze stand-in for tests (no network)."""

import httpx

SHOWS = {
    1: {"name": "Survivor", "network": "CBS", "web": None, "runtime": 43, "seasons": 2, "eps": 4},
    2: {"name": "The Waltons", "network": "CBS", "web": None, "runtime": 50, "seasons": 1, "eps": 5},
    3: {"name": "The Blacklist", "network": "NBC", "web": None, "runtime": 43, "seasons": 1, "eps": 5},
    4: {"name": "Stranger Things", "network": None, "web": "Netflix", "runtime": 60, "seasons": 1, "eps": 3},
    # A made-up franchise for chronology tests: three shows on the same nights at 8, 9 and 10 PM Eastern.
    5: {"name": "City Fire", "network": "NBC", "web": None, "runtime": 43, "seasons": 1, "eps": 4, "hour": 1},
    6: {"name": "City Med", "network": "NBC", "web": None, "runtime": 43, "seasons": 1, "eps": 4, "hour": 2},
    7: {"name": "City Police", "network": "NBC", "web": None, "runtime": 43, "seasons": 1, "eps": 4, "hour": 3},
}


def _show(sid):
    s = SHOWS[sid]
    return {
        "id": sid, "name": s["name"], "status": "Ended", "premiered": "2000-05-31", "ended": "2020-01-01",
        "summary": f"<p>{s['name']} &amp; friends.</p>", "image": {"medium": f"https://img/{sid}.jpg"},
        "network": {"name": s["network"]} if s["network"] else None,
        "webChannel": {"name": s["web"]} if s["web"] else None,
        "externals": {"imdb": f"tt{sid:07d}", "thetvdb": sid * 10}, "averageRuntime": s["runtime"],
    }


def _episodes(sid):
    s = SHOWS[sid]
    out = []
    for season in range(1, s["seasons"] + 1):
        for n in range(1, s["eps"] + 1):
            out.append({
                "id": sid * 1000 + season * 100 + n, "name": f"{s['name']} {season}x{n}", "season": season, "number": n,
                "type": "regular", "airdate": f"20{season:02d}-01-{n:02d}", "airstamp": f"20{season:02d}-01-{n:02d}T{s.get('hour', 1):02d}:00:00+00:00",
                "runtime": s["runtime"], "summary": None,
                "image": {"medium": f"https://img/ep{sid}{season}{n}m.jpg", "original": f"https://img/ep{sid}{season}{n}.jpg"},
            })
    return out


def _special(sid):
    return {"id": sid * 1000 + 99, "name": "Reunion", "season": 1, "number": None, "type": "significant_special",
            "airdate": "2001-02-01", "airstamp": None, "runtime": 60, "summary": None}


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/search/shows":
        q = request.url.params.get("q", "").lower()
        hits = [{"score": 1, "show": _show(i)} for i, s in SHOWS.items() if q in s["name"].lower()]
        return httpx.Response(200, json=hits)
    parts = path.strip("/").split("/")
    if parts[0] == "shows":
        sid = int(parts[1])
        if sid not in SHOWS:
            return httpx.Response(404, json={})
        if len(parts) == 3 and parts[2] == "images":
            return httpx.Response(200, json=[
                {"type": "poster", "main": True, "resolutions": {"original": {"url": f"https://img/p{sid}.jpg"}}},
                {"type": "background", "main": False, "resolutions": {"original": {"url": f"https://img/bg{sid}b.jpg"}}},
                {"type": "background", "main": True, "resolutions": {"original": {"url": f"https://img/bg{sid}.jpg"}}},
            ] if sid != 4 else [])
        if len(parts) == 3 and parts[2] == "episodes":
            return httpx.Response(200, json=_episodes(sid) + [_special(sid)])
        data = _show(sid)
        data["_embedded"] = {
            "seasons": [{"number": n, "name": "", "premiereDate": None} for n in range(1, SHOWS[sid]["seasons"] + 1)],
            "episodes": _episodes(sid),
        }
        return httpx.Response(200, json=data)
    return httpx.Response(404, json={})


def make_client() -> httpx.Client:
    return httpx.Client(base_url="https://api.tvmaze.com", transport=httpx.MockTransport(handler))
