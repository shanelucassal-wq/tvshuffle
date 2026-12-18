"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from sqlalchemy import inspect

from app import __version__, errors
from app.admin.routes import router as admin_router
from app.api import channels, devices, history, library, playback, profiles, providers, system
from app.db import SessionLocal, engine
from app.services.seed import seed_providers


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Reference data is loaded at startup once migrations have created the tables.
    if inspect(engine).has_table("providers"):
        with SessionLocal() as db:
            seed_providers(db)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="TVShuffle API",
        version=__version__,
        description="Shared backend for the TVShuffle Android TV, Google TV and Roku apps. See docs/API-CONTRACTS.md.",
        lifespan=lifespan,
    )
    errors.install(app)
    for module in (system, devices, profiles, providers, library, history, channels, playback):
        app.include_router(module.router, prefix="/v1")
    app.include_router(admin_router)

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/admin")

    return app


app = create_app()
