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


def get_device(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> Device:
    if not authorization or not authorization.lower().startswith("bearer "):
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
