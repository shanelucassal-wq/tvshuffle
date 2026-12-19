"""Request dependencies: database session, device auth, profile selection, admin session."""

from datetime import timedelta

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.errors import ApiError
from app.models import Device, Profile, User
from app.security import as_utc, read_session, token_hash

ADMIN_COOKIE = "tvs_admin"
APP_COOKIE = "tvs_app"  # the phone app's longer sign-in (same owner account)
WEB_DEVICE_NAME = "Phone app"


def _web_device(request: Request, db: Session) -> Device | None:
    """The phone/web app signs in as the owner (cookie) instead of pairing. The X-TVS-Web header must be present:
    other websites can't add it without a CORS preflight this server never allows, so the cookie can't be abused."""
    if request.headers.get("x-tvs-web") != "1":
        return None
    key = get_settings().secret_key
    uid = read_session(request.cookies.get(APP_COOKIE), key) or read_session(request.cookies.get(ADMIN_COOKIE), key)
    user = db.get(User, uid) if uid else None
    if user is None or not user.is_owner:
        return None
    device = db.scalar(select(Device).where(Device.user_id == user.id, Device.platform == "web",
                                            Device.name == WEB_DEVICE_NAME, Device.revoked_at.is_(None)))
    if device is None:
        device = Device(user_id=user.id, platform="web", name=WEB_DEVICE_NAME)
        db.add(device)
        db.commit()
    return device


def get_device(request: Request, authorization: str | None = Header(None), db: Session = Depends(get_db)) -> Device:
    if not authorization or not authorization.lower().startswith("bearer "):
        web = _web_device(request, db)
        if web is not None:
            return web
        raise ApiError(401, "unauthorized", "Missing device token")
    token = authorization.split(" ", 1)[1].strip()
    device = db.scalar(select(Device).where(Device.token_hash == token_hash(token)))
    if device is None or device.revoked_at is not None:
        raise ApiError(401, "unauthorized", "Invalid or revoked device token")
    now = utcnow()
    if device.last_seen_at is None or now - as_utc(device.last_seen_at) > timedelta(minutes=1):
        device.last_seen_at = now
        db.commit()
    return device


def get_profile(
    x_profile_id: str | None = Header(None), device: Device = Depends(get_device), db: Session = Depends(get_db)
) -> Profile:
    """Every profile-scoped request must name a profile that belongs to the device's account."""
    if not x_profile_id:
        raise ApiError(400, "profile_required", "X-Profile-Id header is required")
    profile = db.get(Profile, x_profile_id)
    if profile is None or profile.deleted_at is not None or profile.user_id != device.user_id:
        raise ApiError(404, "not_found", "Profile not found")
    return profile


def owned_profile(profile_id: str, device: Device, db: Session) -> Profile:
    profile = db.get(Profile, profile_id)
    if profile is None or profile.deleted_at is not None or profile.user_id != device.user_id:
        raise ApiError(404, "not_found", "Profile not found")
    return profile


def get_admin_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid = read_session(request.cookies.get(ADMIN_COOKIE), get_settings().secret_key)
    user = db.get(User, uid) if uid else None
    if user is None or not user.is_owner:
        raise ApiError(401, "unauthorized", "Owner sign-in required")
    return user
