"""Small server-rendered admin pages for things that are painful on a TV remote: first-run setup,
owner sign-in, approving pairing codes and revoking devices."""

import time
from collections import defaultdict
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.system import load_branding
from app.config import get_settings
from app.db import get_db, utcnow
from app.deps import ADMIN_COOKIE
from app.errors import ApiError
from app.models import Device, Profile, User
from app.security import hash_secret, read_session, sign_session, verify_secret
from app.services import pairing as pairing_service
from app.services import youtube as yt

router = APIRouter(prefix="/admin", include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

_failed_logins: dict[str, list[float]] = defaultdict(list)
MAX_FAILURES, WINDOW_S = 5, 300


def _render(request: Request, name: str, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, name, {"brand": load_branding(), **ctx})


def _owner(request: Request, db: Session) -> User | None:
    uid = read_session(request.cookies.get(ADMIN_COOKIE), get_settings().secret_key)
    user = db.get(User, uid) if uid else None
    return user if user and user.is_owner else None


def _login_response(user: User) -> RedirectResponse:
    s = get_settings()
    resp = RedirectResponse("/admin", status_code=303)
    resp.set_cookie(
        ADMIN_COOKIE, sign_session(user.id, s.secret_key, s.admin_session_hours),
        httponly=True, samesite="strict", secure=s.cookie_secure, max_age=s.admin_session_hours * 3600,
    )
    return resp


def _has_users(db: Session) -> bool:
    return (db.scalar(select(func.count()).select_from(User)) or 0) > 0


@router.get("", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db), msg: str | None = None, err: str | None = None):
    if not _has_users(db):
        return RedirectResponse("/admin/setup", status_code=303)
    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    devices = db.scalars(
        select(Device).where(Device.user_id == owner.id, Device.revoked_at.is_(None)).order_by(Device.created_at)
    ).all()
    profiles = db.scalars(select(Profile).where(Profile.user_id == owner.id, Profile.deleted_at.is_(None))).all()
    return _render(
        request, "dashboard.html", owner=owner, devices=devices, profiles=profiles,
        pending=pairing_service.pending(db), msg=msg, err=err, yt_configured=yt.client_config(db) is not None,
    )


@router.get("/setup", response_class=HTMLResponse)
def setup_form(request: Request, db: Session = Depends(get_db)):
    if _has_users(db):
        return RedirectResponse("/admin/login", status_code=303)
    return _render(request, "setup.html", err=None)


@router.post("/setup")
def setup(
    request: Request,
    display_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    profile_name: str = Form(...),
    db: Session = Depends(get_db),
):
    if _has_users(db):  # first-run only; cannot be used to create a second owner
        return RedirectResponse("/admin/login", status_code=303)
    if len(password) < 10:
        return _render(request, "setup.html", err="Use a password of at least 10 characters.")
    user = User(email=email.strip().lower(), display_name=display_name.strip(), password_hash=hash_secret(password), is_owner=True)
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, name=profile_name.strip() or display_name.strip()))
    db.commit()
    return _login_response(user)


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, db: Session = Depends(get_db)):
    if not _has_users(db):
        return RedirectResponse("/admin/setup", status_code=303)
    return _render(request, "login.html", err=None)


@router.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    key = request.client.host if request.client else "unknown"
    now = time.time()
    _failed_logins[key] = [t for t in _failed_logins[key] if now - t < WINDOW_S]
    if len(_failed_logins[key]) >= MAX_FAILURES:
        return _render(request, "login.html", err="Too many attempts. Wait a few minutes and try again.")
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_owner or not verify_secret(password, user.password_hash):
        _failed_logins[key].append(now)
        return _render(request, "login.html", err="Email or password is incorrect.")
    _failed_logins.pop(key, None)
    return _login_response(user)


@router.post("/logout")
def logout():
    resp = RedirectResponse("/admin/login", status_code=303)
    resp.delete_cookie(ADMIN_COOKIE)
    return resp


@router.post("/pair")
def approve(request: Request, code: str = Form(...), name: str = Form(""), db: Session = Depends(get_db)):
    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    try:
        device = pairing_service.approve(db, owner, code, name.strip() or None)
    except ApiError as exc:
        return RedirectResponse(f"/admin?err={exc.message}", status_code=303)
    return RedirectResponse(f"/admin?msg=Paired {device.name}", status_code=303)


@router.post("/devices/{device_id}/revoke")
def revoke(device_id: str, request: Request, db: Session = Depends(get_db)):
    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    device = db.get(Device, device_id)
    if device and device.user_id == owner.id:
        device.revoked_at, device.token_hash = utcnow(), None
        db.commit()
    return RedirectResponse("/admin?msg=Device removed", status_code=303)


@router.post("/devices/{device_id}/autopilot")
def toggle_autopilot(device_id: str, request: Request, db: Session = Depends(get_db)):
    """Roku Autopilot on/off for one Roku: the PC acts as that Roku's remote (see docs/TVSHUFFLE-AUTO.md)."""
    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    device = db.get(Device, device_id)
    if device is None or device.user_id != owner.id or device.platform != "roku":
        return RedirectResponse("/admin?err=Roku not found", status_code=303)
    device.autopilot = not device.autopilot
    db.commit()
    state = "on" if device.autopilot else "off"
    return RedirectResponse(f"/admin?msg=Autopilot is {state} for {device.name or 'that Roku'}", status_code=303)


@router.post("/youtube")
def youtube_client(request: Request, client_id: str = Form(...), client_secret: str = Form(...), db: Session = Depends(get_db)):
    """Save the Google OAuth client (type: TVs and Limited Input devices). The secret is stored encrypted."""
    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    try:
        yt.save_client_config(db, client_id, client_secret)
    except ApiError as exc:
        return RedirectResponse(f"/admin?err={exc.message}", status_code=303)
    return RedirectResponse("/admin?msg=YouTube is set up. Connect your account from the TV.", status_code=303)
