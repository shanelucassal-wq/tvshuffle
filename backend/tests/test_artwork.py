"""Show posters, background art and episode stills from TVmaze reach the TV apps."""

from sqlalchemy import select

from app.db import set_now
from app.models import Episode, Show
from app.services import tvmaze
from tests.test_engine import MON_10AM_ET


def test_slots_channels_and_library_carry_artwork(tv):
    c, h = tv
    set_now(MON_10AM_ET)
    sid = c.post("/v1/library", headers=h, json={"show_external": {"id": 3}}).json()["show"]["id"]
    entry = c.get("/v1/library", headers=h).json()[0]
    assert entry["show"]["backdrop_url"] == "https://img/bg3.jpg"  # the main background wins
    assert entry["next_episode"]["image_url"] == "https://img/ep311.jpg"
    ch = c.post("/v1/channels", headers=h, json={"name": "Evening"}).json()
    ch = c.post(f"/v1/channels/{ch['id']}/items", headers=h, json={"source_id": sid}).json()
    assert ch["items"][0]["image_url"] == "https://img/3.jpg"
    item = c.get("/v1/guide", headers=h).json()["slots"][0]["item"]
    assert item["thumbnail_url"] == "https://img/ep311.jpg"
    assert item["poster_url"] == "https://img/3.jpg" and item["backdrop_url"] == "https://img/bg3.jpg"


def test_show_without_background_is_marked_checked(tv, db):
    c, h = tv
    c.post("/v1/library", headers=h, json={"show_external": {"id": 4}})
    show = db.scalar(select(Show).where(Show.tvmaze_id == 4))
    assert show.backdrop_url == ""
    entry = c.get("/v1/library", headers=h).json()[0]
    assert entry["show"]["backdrop_url"] is None


def test_backfill_fills_old_shows_once(tv, db):
    c, h = tv
    c.post("/v1/library", headers=h, json={"show_external": {"id": 1}})
    show = db.scalar(select(Show).where(Show.tvmaze_id == 1))
    show.backdrop_url = None
    for e in db.scalars(select(Episode).where(Episode.show_id == show.id)):
        e.image_url = None
    db.commit()
    assert tvmaze.backfill_artwork(db, pause_seconds=0) == 1
    db.refresh(show)
    assert show.backdrop_url == "https://img/bg1.jpg"
    assert db.scalar(select(Episode).where(Episode.show_id == show.id, Episode.episode_number == 1)).image_url
    assert tvmaze.backfill_artwork(db, pause_seconds=0) == 0
