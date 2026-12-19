"""FastAPI application factory."""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect

from app import __version__, errors
from app.admin.routes import router as admin_router
from app.api import binge, channels, devices, franchises, history, library, playback, profiles, providers, system, youtube
from app.config import get_settings
from app.db import SessionLocal, engine
from app.services.seed import seed_providers
from app.webapp.routes import router as webapp_router

log = logging.getLogger("tvshuffle")


def _youtube_refresh_all() -> None:
    from sqlalchemy import select

    from app.models import ProviderAccount
    from app.services import engine as programming
    from app.services import youtube as yt

    with SessionLocal() as db:
        profile_ids = set(db.scalars(select(ProviderAccount.profile_id).where(
            ProviderAccount.connection_type == "oauth", ProviderAccount.is_active.is_(True))))
        for pid in profile_ids:
            try:
                if yt.refresh_profile(db, pid):
                    programming.regenerate_profile(db, pid)
                    db.commit()
            except Exception as exc:  # noqa: BLE001 - keep the loop alive; the next run retries
                db.rollback()
                log.warning("YouTube refresh failed for a profile: %s", exc)


def _roku_poll() -> None:
    from app.services import roku_autopilot

    if not roku_autopilot._watches:
        return
    with SessionLocal() as db:
        try:
            roku_autopilot.poll_once(db)
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            db.rollback()
            log.warning("Roku Autopilot check failed: %s", exc)


async def _roku_loop(seconds: int) -> None:
    while True:
        await asyncio.sleep(max(seconds, 3))
        await asyncio.to_thread(_roku_poll)


def _artwork_backfill() -> None:
    from app.services import tvmaze

    try:
        with SessionLocal() as db:
            n = tvmaze.backfill_artwork(db)
        if n:
            log.info("Fetched artwork for %d shows", n)
    except Exception as exc:  # noqa: BLE001 - artwork is cosmetic
        log.warning("Artwork backfill failed: %s", exc)


async def _youtube_loop(minutes: int) -> None:
    while True:
        await asyncio.sleep(60)
        await asyncio.to_thread(_youtube_refresh_all)
        await asyncio.sleep(max(minutes, 5) * 60 - 60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Reference data is loaded at startup once migrations have created the tables.
    if inspect(engine).has_table("providers"):
        with SessionLocal() as db:
            seed_providers(db)
    settings = get_settings()
    tasks = []
    if settings.youtube_background_refresh:
        tasks.append(asyncio.create_task(_youtube_loop(settings.youtube_refresh_interval_minutes)))
    if settings.roku_autopilot_loop:
        tasks.append(asyncio.create_task(_roku_loop(settings.roku_poll_seconds)))
    if settings.artwork_backfill:
        tasks.append(asyncio.create_task(asyncio.to_thread(_artwork_backfill)))
    yield
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    app = FastAPI(
        title="TVShuffle API",
        version=__version__,
        description="Shared backend for the TVShuffle Android TV, Google TV and Roku apps. See docs/API-CONTRACTS.md.",
        lifespan=lifespan,
    )
    errors.install(app)
    for module in (system, devices, profiles, providers, library, history, channels, playback, youtube, franchises, binge):
        app.include_router(module.router, prefix="/v1")
    app.include_router(admin_router)
    app.include_router(webapp_router)
    here = Path(__file__).parent
    app.mount("/admin/static", StaticFiles(directory=str(here / "admin" / "static")), name="admin-static")
    app.mount("/app/static", StaticFiles(directory=str(here / "webapp" / "static")), name="app-static")

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/admin")

    return app


app = create_app()
