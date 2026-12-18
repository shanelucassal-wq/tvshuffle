"""Device pairing: TV asks for a code, owner approves it, TV collects its token once."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.errors import ApiError
from app.models import Device, PairingCode, User
from app.security import as_utc, new_pairing_code, new_token, token_hash


def start(db: Session, platform: str, info: dict) -> tuple[PairingCode, str]:
    settings = get_settings()
    now = utcnow()
    # Avoid handing out a code that is currently live.
    for _ in range(20):
        code = new_pairing_code()
        clash = db.scalar(
            select(PairingCode).where(PairingCode.code == code, PairingCode.expires_at > now)
        )
        if clash is None:
            break
    poll_secret = new_token(24)
    pairing = PairingCode(
        code=code,
        poll_secret_hash=token_hash(poll_secret),
        platform=platform,
        device_info_json=info,
        expires_at=now + timedelta(seconds=settings.pairing_ttl_seconds),
    )
    db.add(pairing)
    db.commit()
    return pairing, poll_secret


def poll(db: Session, pairing_id: str, poll_secret: str) -> dict:
    pairing = db.get(PairingCode, pairing_id)
    if pairing is None or pairing.poll_secret_hash != token_hash(poll_secret):
        raise ApiError(404, "not_found", "Pairing request not found")
    if pairing.token_issued_at is not None:
        return {"status": "consumed"}
    if pairing.approved_device_id is None:
        if as_utc(pairing.expires_at) <= utcnow():
            return {"status": "expired"}
        return {"status": "pending"}
    device = db.get(Device, pairing.approved_device_id)
    token = new_token()
    device.token_hash = token_hash(token)
    pairing.token_issued_at = utcnow()
    db.commit()
    return {"status": "approved", "device_token": token, "device_id": device.id}


def approve(db: Session, owner: User, code: str, name: str | None) -> Device:
    code = code.strip().upper().replace(" ", "").replace("-", "")
    pairing = db.scalar(
        select(PairingCode)
        .where(PairingCode.code == code, PairingCode.approved_device_id.is_(None))
        .order_by(PairingCode.created_at.desc())
    )
    if pairing is None or as_utc(pairing.expires_at) <= utcnow():
        raise ApiError(404, "not_found", "No pending pairing request with that code (it may have expired)")
    info = pairing.device_info_json or {}
    device = Device(
        user_id=owner.id,
        platform=pairing.platform,
        name=name or info.get("name") or f"{pairing.platform.replace('_', ' ').title()} {info.get('model') or ''}".strip(),
        model=info.get("model"),
        os_version=info.get("os_version"),
        app_version=info.get("app_version"),
    )
    db.add(device)
    db.flush()
    pairing.approved_device_id = device.id
    db.commit()
    return device


def pending(db: Session) -> list[PairingCode]:
    return list(
        db.scalars(
            select(PairingCode)
            .where(PairingCode.approved_device_id.is_(None), PairingCode.expires_at > utcnow())
            .order_by(PairingCode.created_at.desc())
        )
    )
