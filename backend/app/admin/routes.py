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
from app.services import roku_autopilot, roku_ecp, service_links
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


# ---------- Roku service links (Roku Autopilot only; the Android apps don't use these) ----------
ROKU_RESULT_LABELS = {
    "exact_episode": "Played the exact episode by itself",
    "wrong_episode": "Played, but a different episode",
    "series_started": "Started the show (episode it chose)",
    "show_page": "Opened the show's page, didn't play",
    "app_home": "Opened the app's home page",
    "nothing": "Nothing happened / error",
}
TEST_KIND_LABELS = {"episode": "Episode link", "series": "Show link", "app": "No link",
                    "youtube_live": "YouTube (live)", "youtube_short": "YouTube (shortFormVideo)"}


def _rokus(db: Session, owner: User) -> list[Device]:
    return list(db.scalars(select(Device).where(
        Device.user_id == owner.id, Device.revoked_at.is_(None), Device.platform == "roku", Device.lan_ip.is_not(None))))


def _link_rows(db: Session, owner: User) -> list[dict]:
    from app.models import LibraryEntry, Profile as P
    from app.services.library import ordered_episodes, watched_ids

    rows, seen = [], set()
    entries = db.scalars(select(LibraryEntry).join(P, P.id == LibraryEntry.profile_id).where(
        P.user_id == owner.id, P.deleted_at.is_(None), LibraryEntry.status == "active",
        LibraryEntry.preferred_provider_id.is_not(None)))
    for e in entries:
        key = (e.show_id, e.preferred_provider_id)
        if key in seen:
            continue
        seen.add(key)
        eps = ordered_episodes(db, e.show_id, e.include_specials)
        watched = watched_ids(db, e.profile_id, [x.id for x in eps])
        nxt = next((x for x in eps if x.id not in watched), None)
        prov = e.preferred_provider
        rows.append({
            "show": e.show, "provider": prov, "next": nxt,
            "show_link": service_links.find(db, e.show_id, prov.id, None),
            "episode_link": service_links.find(db, e.show_id, prov.id, nxt.id) if nxt else None,
        })
    return sorted(rows, key=lambda r: (r["provider"].name, r["show"].title))


@router.get("/roku-links", response_class=HTMLResponse)
def roku_links(request: Request, db: Session = Depends(get_db), msg: str | None = None, err: str | None = None,
               test: str | None = None):
    from app.models import RokuLinkTest

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    pending = db.get(RokuLinkTest, test) if test else None
    results = db.scalars(select(RokuLinkTest).where(RokuLinkTest.result.is_not(None))
                         .order_by(RokuLinkTest.created_at.desc()).limit(100)).all()
    return _render(request, "roku_links.html", rows=_link_rows(db, owner), rokus=_rokus(db, owner), pending=pending,
                   results=results, result_labels=ROKU_RESULT_LABELS, kind_labels=TEST_KIND_LABELS, msg=msg, err=err)


@router.post("/roku-links/save")
def roku_links_save(request: Request, show_id: str = Form(...), provider: str = Form(...), episode_id: str = Form(""),
                    show_url: str = Form(""), show_cid: str = Form(""), episode_url: str = Form(""),
                    episode_cid: str = Form(""), db: Session = Depends(get_db)):
    from app.models import Provider, Show

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    prov = db.scalar(select(Provider).where(Provider.slug == provider))
    show = db.get(Show, show_id)
    if prov is None or show is None:
        return RedirectResponse("/admin/roku-links?err=Show not found", status_code=303)
    try:
        service_links.save(db, show.id, prov, None, show_url, show_cid)
        if episode_id:
            service_links.save(db, show.id, prov, episode_id, episode_url, episode_cid)
    except ApiError as exc:
        db.rollback()
        return RedirectResponse(f"/admin/roku-links?err={show.title}: {exc.message}", status_code=303)
    db.commit()
    return RedirectResponse(f"/admin/roku-links?msg=Saved {show.title}", status_code=303)


def _start_test(db: Session, provider_slug: str, title: str, kind: str, content_id: str | None) -> str:
    from app.models import RokuLinkTest

    t = RokuLinkTest(provider_slug=provider_slug, title=title[:300], link_kind=kind, content_id=content_id)
    db.add(t)
    db.commit()
    return t.id


@router.post("/roku-links/test")
def roku_links_test(request: Request, device_id: str = Form(...), show_id: str = Form(...), provider: str = Form(...),
                    kind: str = Form(...), episode_id: str = Form(""), db: Session = Depends(get_db)):
    """Send one deep link to the Roku now (no session, nothing recorded as watched), then ask what happened."""
    from app.models import Provider, Show

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    device = db.get(Device, device_id)
    prov = db.scalar(select(Provider).where(Provider.slug == provider))
    show = db.get(Show, show_id)
    if device is None or device.user_id != owner.id or not device.lan_ip or prov is None or show is None:
        return RedirectResponse("/admin/roku-links?err=Roku or show not found", status_code=303)
    try:
        app_id = roku_autopilot._app_id(device.lan_ip, prov.slug, prov.name)
        link = service_links.find(db, show.id, prov.id, episode_id or None) if kind != "app" else None
        if kind != "app" and link is None:
            return RedirectResponse("/admin/roku-links?err=Save a link first", status_code=303)
        media = {"episode": "episode", "series": "series"}.get(kind)
        roku_ecp.launch(device.lan_ip, app_id, content_id=link.content_id if link else None, media_type=media)
    except ApiError as exc:
        return RedirectResponse(f"/admin/roku-links?err={exc.message}", status_code=303)
    tid = _start_test(db, prov.slug, show.title, kind, link.content_id if link else None)
    return RedirectResponse(f"/admin/roku-links?test={tid}", status_code=303)


@router.post("/roku-links/youtube-test")
def roku_links_youtube(request: Request, device_id: str = Form(...), media: str = Form("live"), db: Session = Depends(get_db)):
    from app.models import YouTubeVideo

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    device = db.get(Device, device_id)
    video = db.scalar(select(YouTubeVideo).order_by(YouTubeVideo.published_at.desc()))
    if device is None or device.user_id != owner.id or not device.lan_ip or video is None:
        return RedirectResponse("/admin/roku-links?err=Need a Roku and at least one YouTube video in TVShuffle", status_code=303)
    media_type = "live" if media == "live" else "shortFormVideo"
    try:
        app_id = roku_autopilot._app_id(device.lan_ip, "youtube", "YouTube")
        roku_ecp.launch(device.lan_ip, app_id, content_id=video.youtube_id, media_type=media_type)
    except ApiError as exc:
        return RedirectResponse(f"/admin/roku-links?err={exc.message}", status_code=303)
    kind = "youtube_live" if media == "live" else "youtube_short"
    tid = _start_test(db, "youtube", video.title, kind, video.youtube_id)
    return RedirectResponse(f"/admin/roku-links?test={tid}", status_code=303)


@router.post("/roku-links/result")
def roku_links_result(request: Request, test_id: str = Form(...), result: str = Form(...), db: Session = Depends(get_db)):
    from app.models import RokuLinkTest

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    t = db.get(RokuLinkTest, test_id)
    if t is None or result not in ROKU_RESULT_LABELS:
        return RedirectResponse("/admin/roku-links?err=Test not found", status_code=303)
    t.result = result
    db.commit()
    return RedirectResponse("/admin/roku-links?msg=Result saved. Thank you!", status_code=303)
