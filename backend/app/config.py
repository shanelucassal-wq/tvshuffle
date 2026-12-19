"""Runtime configuration. Every value can be set with a TVSHUFFLE_* environment variable or a .env file."""

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TVSHUFFLE_", env_file=".env", extra="ignore")

    database_url: str = f"sqlite:///{BACKEND_DIR / 'tvshuffle.db'}"
    # Signs the admin page session cookie. If not set, a random key is created once in backend/.secret_key.
    secret_key: str = ""
    branding_file: Path = BACKEND_DIR / "branding.json"
    pairing_ttl_seconds: int = 600
    pairing_poll_interval_seconds: int = 3
    admin_session_hours: int = 12
    # Set true when the backend is served over HTTPS so the admin cookie is marked Secure.
    cookie_secure: bool = False
    # Check followed YouTube channels for new uploads in the background (every few hours, per channel).
    youtube_background_refresh: bool = True
    youtube_refresh_interval_minutes: int = 30
    # Roku Autopilot: how often the PC asks a Roku what's playing while it is following a program.
    roku_autopilot_loop: bool = True
    roku_poll_seconds: int = 10
    # Fetch show and episode artwork from TVmaze, once, for shows added before artwork was stored.
    artwork_backfill: bool = True


def _local_secret() -> str:
    path = BACKEND_DIR / ".secret_key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:  # pragma: no cover - Windows
            pass
    return path.read_text(encoding="utf-8").strip()


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.secret_key:
        settings.secret_key = _local_secret()
    return settings
