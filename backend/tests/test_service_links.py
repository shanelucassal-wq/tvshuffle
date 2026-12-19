"""Roku service links: parsing pasted addresses, the launch levels Roku Autopilot uses, and the admin test page."""

from datetime import UTC, datetime

import pytest

from app.errors import ApiError
from app.models import RokuLinkTest, YouTubeChannel, YouTubeVideo
from app.services import service_links
from app.services.service_links import parse
from tests.test_roku_autopilot import lineup, roku, setup_roku  # noqa: F401  (roku is a fixture)


@pytest.mark.parametrize("slug,url,expected", [
    ("netflix", "https://www.netflix.com/title/70281312", "70281312"),
    ("netflix", "netflix.com/watch/70296735?trackId=1", "70296735"),
    ("hulu", "https://www.hulu.com/series/american-dad-977c8e25-cde0-41b7-80ce-e746f2d2093f", "american-dad-977c8e25-cde0-41b7-80ce-e746f2d2093f"),
    ("disney_plus", "https://www.disneyplus.com/browse/entity-8e06a8b7-d667-4e31-939d-f40a6dd78a88", "8e06a8b7-d667-4e31-939d-f40a6dd78a88"),
    ("peacock", "https://www.peacocktv.com/watch-online/tv/the-office/4902514835143843112", "4902514835143843112"),
    ("paramount_plus", "https://www.paramountplus.com/shows/survivor/", "survivor"),
    ("prime_video", "https://www.amazon.com/gp/video/detail/B0B8TQ1C6Z/ref=atv_dp", "B0B8TQ1C6Z"),
    ("apple_tv", "https://tv.apple.com/us/show/ted-lasso/umc.cmc.vtoh0mn0xn7t3c643xqonfzy", "umc.cmc.vtoh0mn0xn7t3c643xqonfzy"),
    ("youtube", "https://www.youtube.com/watch?v=6ZMXE5PXPqU", "6ZMXE5PXPqU"),
])
def test_parse(slug, url, expected):
    assert parse(slug, url) == expected


def test_parse_rejects_other_services_and_pages_without_ids():
    with pytest.raises(ApiError):
        parse("netflix", "https://www.hulu.com/series/x")
    with pytest.raises(ApiError):
        parse("netflix", "https://www.netflix.com/browse")


def _save(client, show_id, provider, show_url="", episode_id="", episode_url=""):
    return client.post("/admin/roku-links/save", data={
        "show_id": show_id, "provider": provider, "show_url": show_url, "episode_id": episode_id, "episode_url": episode_url,
    }, follow_redirects=False)


def test_autopilot_uses_episode_link_then_show_link_then_app(owner_client, roku):  # noqa: F811
    h = setup_roku(owner_client)
    _, slots = lineup(owner_client, h)
    blacklist = slots[0]["item"]
    show_id = owner_client.get("/v1/library", headers=h).json()
    show_id = next(e["show"]["id"] for e in show_id if e["show"]["title"] == "The Blacklist")

    # A show link: the app is asked to play the series (it picks the episode from its own bookmarks).
    r = _save(owner_client, show_id, "peacock", show_url="https://www.peacocktv.com/watch-online/tv/the-blacklist/123456")
    assert "Saved" in r.headers["location"]
    out = owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h).json()
    assert roku.launched[-1] == "593099?contentId=123456&mediaType=series"
    assert "It should pick up your next episode: Season 1, Episode 1" in out["text"]

    # An episode link for that episode wins.
    _save(owner_client, show_id, "peacock", show_url="https://www.peacocktv.com/watch-online/tv/the-blacklist/123456",
          episode_id=blacklist["id"], episode_url="https://www.peacocktv.com/watch/playback/vod/777")
    out = owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h).json()
    assert roku.launched[-1] == "593099?contentId=777&mediaType=episode"
    assert out["text"].startswith("Peacock is opening The Blacklist, Season 1, Episode 1")

    # Clearing both links goes back to opening the app.
    _save(owner_client, show_id, "peacock", episode_id=blacklist["id"])
    owner_client.post("/v1/playback/remote-launch", json={"slot_id": slots[0]["id"]}, headers=h)
    assert roku.launched[-1] == "593099"


def test_wrong_service_address_is_refused(owner_client, roku):  # noqa: F811
    h = setup_roku(owner_client)
    lineup(owner_client, h)
    show_id = next(e["show"]["id"] for e in owner_client.get("/v1/library", headers=h).json() if e["show"]["title"] == "The Blacklist")
    r = _save(owner_client, show_id, "peacock", show_url="https://www.netflix.com/title/1")
    assert "err=" in r.headers["location"]


def test_admin_page_tests_and_records_results(owner_client, roku, db):  # noqa: F811
    h = setup_roku(owner_client)
    lineup(owner_client, h)
    page = owner_client.get("/admin/roku-links")
    assert page.status_code == 200 and "The Blacklist" in page.text and "Survivor" in page.text
    show_id = next(e["show"]["id"] for e in owner_client.get("/v1/library", headers=h).json() if e["show"]["title"] == "The Blacklist")
    _save(owner_client, show_id, "peacock", show_url="https://www.peacocktv.com/watch-online/tv/the-blacklist/123456")
    device_id = db.scalar(__import__("sqlalchemy").select(__import__("app.models", fromlist=["Device"]).Device.id)
                          .where(__import__("app.models", fromlist=["Device"]).Device.platform == "roku"))
    r = owner_client.post("/admin/roku-links/test", data={"device_id": device_id, "show_id": show_id, "provider": "peacock",
                                                          "kind": "series"}, follow_redirects=False)
    assert "test=" in r.headers["location"]
    assert roku.launched[-1] == "593099?contentId=123456&mediaType=series"
    tid = r.headers["location"].split("test=")[1]
    assert "what happened?" in owner_client.get(r.headers["location"]).text
    owner_client.post("/admin/roku-links/result", data={"test_id": tid, "result": "series_started"}, follow_redirects=False)
    db.expire_all()
    assert db.get(RokuLinkTest, tid).result == "series_started"
    assert "Started the show" in owner_client.get("/admin/roku-links").text
    # Nothing was recorded as watched by a test launch.
    assert [x for x in owner_client.get("/v1/history", headers=h).json() if x["status"] != "skipped"] == []


def test_youtube_test_uses_live_media_type(owner_client, roku, db):  # noqa: F811
    setup_roku(owner_client)
    ch = YouTubeChannel(youtube_id="UCx", title="Chan")
    db.add(ch)
    db.flush()
    db.add(YouTubeVideo(youtube_id="6ZMXE5PXPqU", channel_id=ch.id, title="Video", published_at=datetime(2026, 12, 1, tzinfo=UTC)))
    db.commit()
    from app.models import Device
    from sqlalchemy import select
    device_id = db.scalar(select(Device.id).where(Device.platform == "roku"))
    owner_client.post("/admin/roku-links/youtube-test", data={"device_id": device_id, "media": "live"}, follow_redirects=False)
    assert roku.launched[-1] == "837?contentId=6ZMXE5PXPqU&mediaType=live"


def test_android_gets_deep_link_only_when_a_link_is_saved(tv):
    c, h = tv
    sid = c.post("/v1/library", headers=h, json={"show_external": {"id": 3}}).json()["show"]["id"]  # The Blacklist
    ch = c.post("/v1/channels", headers=h, json={"name": "Evening"}).json()
    ch = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": sid}).json()
    item = c.get("/v1/guide", headers=h).json()["slots"][0]["item"]
    before = c.get("/v1/playback/resolve", params={"item_id": item["id"], "platform": "android_tv"}, headers=h).json()
    assert [p["type"] for p in before["plans"]] == ["open_app", "manual"]  # unchanged without a link

    _save(c, sid, "peacock", show_url="www.peacocktv.com/watch-online/tv/the-blacklist/123456")
    after = c.get("/v1/playback/resolve", params={"item_id": item["id"], "platform": "android_tv"}, headers=h).json()
    assert [p["type"] for p in after["plans"]] == ["deep_link", "open_app", "manual"]
    dl = after["plans"][0]
    assert dl["uri"] == "https://www.peacocktv.com/watch-online/tv/the-blacklist/123456" and dl["link_level"] == "series"
    assert dl["android_package"] == after["plans"][1]["android_package"]

    _save(c, sid, "peacock", show_url="https://www.peacocktv.com/watch-online/tv/the-blacklist/123456",
          episode_id=item["id"], episode_url="https://www.peacocktv.com/watch/playback/vod/777")
    ep = c.get("/v1/playback/resolve", params={"item_id": item["id"], "platform": "android_tv"}, headers=h).json()["plans"][0]
    assert ep["link_level"] == "episode"
    # Peacock episode pages become Peacock's own deeplink form (its TV app ignores /watch/ addresses).
    assert ep["uri"] == "https://www.peacocktv.com/deeplink?deeplinkData=%7B%22pvid%22%3A%22777%22%2C%22type%22%3A%22PROGRAMME%22%2C%22action%22%3A%22PLAY%22%7D"
    _save(c, sid, "peacock", show_url="https://www.peacocktv.com/watch-online/tv/the-blacklist/123456", episode_id=item["id"],
          episode_url="https://www.peacocktv.com/watch-online/tv/the-blacklist/123456/seasons/1/episodes/pilot-episode-1/a07680f7-537d-36b5-ac74-03896c8b738a")
    ep = c.get("/v1/playback/resolve", params={"item_id": item["id"], "platform": "android_tv"}, headers=h).json()["plans"][0]
    assert "a07680f7-537d-36b5-ac74-03896c8b738a" in ep["uri"] and ep["uri"].startswith("https://www.peacocktv.com/deeplink?")


def test_prime_roku_links_use_movie_media_type():
    assert service_links.roku_media_type("prime_video", "episode") == "movie"
    assert service_links.roku_media_type("prime_video", "series") == "movie"
    assert service_links.roku_media_type("peacock", "episode") == "episode"
