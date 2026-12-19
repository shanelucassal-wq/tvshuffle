"""The phone companion app: one web page (served here, no app store) that drives the whole system through the
same /v1 API the TVs use. It signs in with the owner's admin email and password and stays signed in for
APP_SESSION_DAYS. See app.deps._web_device for how its requests are authorised."""

import time
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin.routes import MAX_FAILURES, WINDOW_S, _failed_logins
from app.config import get_settings
from app.db import get_db
from app.deps import ADMIN_COOKIE, APP_COOKIE
from app.models import Device, User
from app.security import read_session, sign_session, verify_secret

router = APIRouter(prefix="/app", include_in_schema=False)
STATIC = Path(__file__).parent / "static"
APP_SESSION_DAYS = 60


def _owner(request: Request, db: Session) -> User | None:
    key = get_settings().secret_key
    uid = read_session(request.cookies.get(APP_COOKIE), key) or read_session(request.cookies.get(ADMIN_COOKIE), key)
    user = db.get(User, uid) if uid else None
    return user if user and user.is_owner else None


@router.get("")
@router.get("/")
def page():
    return FileResponse(STATIC / "app.html", headers={"Cache-Control": "no-cache"})


@router.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@router.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    key = request.client.host if request.client else "unknown"
    now = time.time()
    _failed_logins[key] = [t for t in _failed_logins[key] if now - t < WINDOW_S]
    if len(_failed_logins[key]) >= MAX_FAILURES:
        return JSONResponse({"ok": False, "error": "Too many attempts. Wait a few minutes and try again."}, status_code=429)
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_owner or not verify_secret(password, user.password_hash):
        _failed_logins[key].append(now)
        return JSONResponse({"ok": False, "error": "Email or password is incorrect."}, status_code=401)
    _failed_logins.pop(key, None)
    s = get_settings()
    resp = JSONResponse({"ok": True})
    resp.set_cookie(APP_COOKIE, sign_session(user.id, s.secret_key, APP_SESSION_DAYS * 24), httponly=True,
                    samesite="lax", secure=s.cookie_secure, max_age=APP_SESSION_DAYS * 86400)
    return resp


@router.post("/logout")
def logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(APP_COOKIE)
    return resp


@router.get("/rokus")
def rokus(request: Request, db: Session = Depends(get_db)):
    """The owner's Rokus that Autopilot can open apps on (for the phone's "Play on Roku")."""
    if request.headers.get("x-tvs-web") != "1" or (owner := _owner(request, db)) is None:
        return JSONResponse({"error": "Sign in first"}, status_code=401)
    out = [{"id": d.id, "name": d.name or "Roku", "autopilot": d.autopilot, "ready": bool(d.lan_ip and d.autopilot)}
           for d in db.scalars(select(Device).where(Device.user_id == owner.id, Device.platform == "roku",
                                                     Device.revoked_at.is_(None)))]
    return {"rokus": out}
