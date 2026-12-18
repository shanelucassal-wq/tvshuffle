"""In-memory stand-in for Google OAuth and the YouTube Data API (no network)."""

import json
from urllib.parse import parse_qs

import httpx

CHANNELS = {
    "UCaaaaaaaaaaaaaaaaaaaaaa": {"title": "Science Channel", "handle": "@science"},
    "UCbbbbbbbbbbbbbbbbbbbbbb": {"title": "Cooking Channel", "handle": "@cooking"},
}
# video id -> (channel, title, publishedAt, ISO duration, live, embeddable)
VIDEOS = {
    "sci00000001": ("UCaaaaaaaaaaaaaaaaaaaaaa", "Sci old", "2026-12-01T10:00:00Z", "PT12M30S", "none", True),
    "sci00000002": ("UCaaaaaaaaaaaaaaaaaaaaaa", "Sci new", "2026-12-10T10:00:00Z", "PT20M", "none", True),
    "sci0000short": ("UCaaaaaaaaaaaaaaaaaaaaaa", "Sci short", "2026-12-11T10:00:00Z", "PT45S", "none", True),
    "cook0000001": ("UCbbbbbbbbbbbbbbbbbbbbbb", "Cook old", "2026-12-02T10:00:00Z", "PT9M", "none", True),
    "cook0000002": ("UCbbbbbbbbbbbbbbbbbbbbbb", "Cook new", "2026-12-12T10:00:00Z", "PT1H2M", "none", True),
    "cook00blocked": ("UCbbbbbbbbbbbbbbbbbbbbbb", "Cook not embeddable", "2026-12-13T10:00:00Z", "PT5M", "none", False),
}


class State:
    def __init__(self):
        self.approved = False
        self.denied = False
        self.calls: list[str] = []
        self.revoked: list[str] = []


def _thumb(url):
    return {"high": {"url": url}}


def make_client(state: State) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        url = req.url
        state.calls.append(url.path)
        if url.host == "oauth2.googleapis.com":
            form = {k: v[0] for k, v in parse_qs(req.content.decode()).items()}
            if url.path == "/device/code":
                return httpx.Response(200, json={"device_code": "dev-123", "user_code": "ABCD-EFGH",
                                                 "verification_url": "https://www.google.com/device",
                                                 "expires_in": 1800, "interval": 5})
            if url.path == "/revoke":
                state.revoked.append(form.get("token"))
                return httpx.Response(200)
            if form.get("grant_type") == "refresh_token":
                return httpx.Response(200, json={"access_token": "acc-2", "expires_in": 3599})
            if state.denied:
                return httpx.Response(403, json={"error": "access_denied"})
            if not state.approved:
                return httpx.Response(428, json={"error": "authorization_pending"})
            return httpx.Response(200, json={"access_token": "acc-1", "refresh_token": "ref-1", "expires_in": 3599})
        assert req.headers["Authorization"].startswith("Bearer acc-")
        q = {k: v[0] for k, v in parse_qs(url.query.decode()).items()}
        path = url.path.rsplit("/", 1)[-1]
        if path == "subscriptions":
            return httpx.Response(200, json={"items": [
                {"snippet": {"title": c["title"], "resourceId": {"channelId": cid}, "thumbnails": _thumb(f"https://t/{cid}")}}
                for cid, c in CHANNELS.items()]})
        if path == "channels":
            if "forHandle" in q:
                ids = [cid for cid, c in CHANNELS.items() if c["handle"] == q["forHandle"]]
            else:
                ids = [q["id"]] if q["id"] in CHANNELS else []
            return httpx.Response(200, json={"items": [
                {"id": cid, "snippet": {"title": CHANNELS[cid]["title"], "thumbnails": _thumb("https://t/c")},
                 "contentDetails": {"relatedPlaylists": {"uploads": "UU" + cid[2:]}}} for cid in ids]})
        if path == "playlistItems":
            cid = "UC" + q["playlistId"][2:]
            return httpx.Response(200, json={"items": [
                {"contentDetails": {"videoId": vid}} for vid, v in VIDEOS.items() if v[0] == cid]})
        if path == "videos":
            out = []
            for vid in q["id"].split(","):
                cid, title, pub, dur, live, emb = VIDEOS[vid]
                out.append({"id": vid, "snippet": {"title": title, "publishedAt": pub, "liveBroadcastContent": live,
                                                   "thumbnails": _thumb(f"https://i/{vid}")},
                            "contentDetails": {"duration": dur}, "status": {"embeddable": emb}})
            return httpx.Response(200, json={"items": out})
        return httpx.Response(404, text=json.dumps({"error": "unknown"}))

    return httpx.Client(transport=httpx.MockTransport(handler))
