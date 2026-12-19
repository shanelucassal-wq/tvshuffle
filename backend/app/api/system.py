import json

from fastapi import APIRouter

from app import __version__
from app.config import get_settings
from app.schemas import Branding, Health

router = APIRouter(tags=["system"])

DEFAULT_BRANDING = {
    "name": "TVShuffle",
    "tagline": "Your TV. Your Shows. Your Schedule.",
    "colors": {"primary": "#D7263D", "accent": "#F2B544", "background": "#0A0A0D", "surface": "#18161D", "text": "#F6F3EC"},
    "logo_url": None,
}


def load_branding() -> dict:
    path = get_settings().branding_file
    data = dict(DEFAULT_BRANDING)
    if path.exists():
        data.update(json.loads(path.read_text(encoding="utf-8")))
    return data


@router.get("/health", response_model=Health)
def health() -> Health:
    return Health(status="ok", version=__version__, api_version="v1")


@router.get("/branding", response_model=Branding)
def branding() -> Branding:
    return Branding(**load_branding())
