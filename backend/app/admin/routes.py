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
from app.models import Device, Episode, Profile, User
from app.security import hash_secret, read_session, sign_session, verify_secret
from app.services import pairing as pairing_service
from app.services import chronology, roku_autopilot, roku_ecp, service_links
from app.services import youtube as yt

router = APIRouter(prefix="/admin", include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

_failed_logins: dict[str, list[float]] = defaultdict(list)
MAX_FAILURES, WINDOW_S = 5, 300


def _render(request: Request, name: str, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, name, {"brand": load_branding(), **ctx})


def _owner(request: Request, db: Session) -> User | None:
    from app.deps import APP_COOKIE  # the phone app's sign-in also opens these pages

    key = get_settings().secret_key
    uid = read_session(request.cookies.get(ADMIN_COOKIE), key) or read_session(request.cookies.get(APP_COOKIE), key)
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


# Where to look for a show's page on each service: a web search limited to the service's site (no service API needed).
FIND_SITES = {
    "netflix": "netflix.com/title", "prime_video": "amazon.com/gp/video/detail", "peacock": "peacocktv.com",
    "hulu": "hulu.com/series", "disney_plus": "disneyplus.com", "paramount_plus": "paramountplus.com/shows",
    "max": "max.com", "apple_tv": "tv.apple.com", "espn": "espn.com",
}


def _find_url(provider_slug: str, title: str) -> str | None:
    from urllib.parse import quote_plus

    site = FIND_SITES.get(provider_slug)
    return f"https://www.google.com/search?q={quote_plus(f'site:{site} "{title}"')}" if site else None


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
            "find_url": _find_url(prov.slug, e.show.title),
        })
    # Shows still missing a link come first.
    return sorted(rows, key=lambda r: (r["show_link"] is not None or r["episode_link"] is not None, r["provider"].name, r["show"].title))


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
        media = service_links.roku_media_type(prov.slug, media) if media else None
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


# ---------- Franchises (Phase 4): build franchises, crossovers, story orders and corrections on the PC ----------
def _owner_shows(db: Session, owner: User):
    from app.models import LibraryEntry, Profile as P, Show

    return list(db.scalars(select(Show).join(LibraryEntry, LibraryEntry.show_id == Show.id).join(P, P.id == LibraryEntry.profile_id)
                           .where(P.user_id == owner.id, P.deleted_at.is_(None), LibraryEntry.status != "removed")
                           .distinct().order_by(Show.sort_title)))


def _go(fid: str | None = None, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    from urllib.parse import quote

    base = f"/admin/franchises/{fid}" if fid else "/admin/franchises"
    q = f"?msg={quote(msg)}" if msg else (f"?err={quote(err)}" if err else "")
    return RedirectResponse(base + q, status_code=303)


@router.get("/franchises", response_class=HTMLResponse)
def franchises_page(request: Request, db: Session = Depends(get_db), msg: str | None = None, err: str | None = None):
    from app.api.franchises import franchise_out
    from app.models import Franchise

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    fr = [franchise_out(db, f) for f in db.scalars(select(Franchise).order_by(Franchise.name))]
    return _render(request, "franchises.html", franchises=fr, shows=_owner_shows(db, owner), msg=msg, err=err)


@router.post("/franchises")
async def franchises_create(request: Request, db: Session = Depends(get_db)):
    from app.api import franchises as fapi

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    form = await request.form()
    name, show_ids = str(form.get("name", "")).strip(), [str(v) for v in form.getlist("show_id")]
    if not name or len(show_ids) < 1:
        return _go(err="Give the franchise a name and tick at least one show")
    try:
        f = fapi.create(db, name, show_ids)
    except ApiError as exc:
        return _go(err=exc.message)
    db.commit()
    return _go(f.id, msg=f"Created {name}")


@router.get("/franchises/{fid}", response_class=HTMLResponse)
def franchise_page(fid: str, request: Request, db: Session = Depends(get_db), mode: str = "franchise",
                   msg: str | None = None, err: str | None = None):
    from app.models import CrossoverEvent, Franchise, Show

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    f = db.get(Franchise, fid)
    if f is None:
        return _go(err="Franchise not found")
    mode = "story" if mode == "story" else "franchise"
    placed = chronology.franchise_order(db, f.id, mode)
    titles = {m.show_id: db.get(Show, m.show_id).title for m in f.members}
    events = list(db.scalars(select(CrossoverEvent).where(CrossoverEvent.franchise_id == f.id).order_by(CrossoverEvent.created_at)))
    ev_rows = []
    for ev in events:
        parts = []
        for p in ev.parts:
            e = db.get(Episode, p.episode_id)
            parts.append(f"{titles.get(e.show_id) or db.get(Show, e.show_id).title} S{e.season_number:02d}E{(e.episode_number or 0):02d}")
        ev_rows.append({"event": ev, "parts": parts})
    suggestions = []
    for g in chronology.suggest_crossovers(db, f.id)[:40]:
        suggestions.append({"ids": ",".join(e.id for e in g), "date": g[0].original_air_date,
                            "labels": [f"{titles[e.show_id]} S{e.season_number:02d}E{(e.episode_number or 0):02d}" for e in g]})
    story = chronology.story_ordering(db, "franchise", f.id)
    return _render(request, "franchise.html", f=f, mode=mode, placed=placed, titles=titles, events=ev_rows,
                   suggestions=suggestions, story=story, issues=chronology.validate(db, f.id),
                   other_shows=[s for s in _owner_shows(db, owner) if s.id not in titles], msg=msg, err=err)


@router.post("/franchises/{fid}/crossover")
def franchise_crossover(fid: str, request: Request, name: str = Form(""), lines: str = Form(""), ids: str = Form(""),
                        confidence: str = Form("likely"), source: str = Form(""), db: Session = Depends(get_db)):
    from app.models import Franchise, Show

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    f = db.get(Franchise, fid)
    if f is None:
        return _go(err="Franchise not found")
    if confidence not in ("confirmed", "likely", "estimated"):
        confidence = "likely"
    if ids:
        episode_ids = [i for i in ids.split(",") if i]
    else:
        # Lines may name any show in TVShuffle, so one-off crossovers with outside shows work too.
        shows = [db.get(Show, m.show_id) for m in f.members] + [s for s in _owner_shows(db, owner)
                                                               if s.id not in {m.show_id for m in f.members}]
        eps, unmatched = chronology.match_lines(db, shows, lines)
        if unmatched:
            return _go(fid, err="Couldn't find: " + "; ".join(unmatched[:5]))
        episode_ids = [e.id for e in eps]
    try:
        chronology.create_crossover(db, name or "Crossover", episode_ids, f.id, confidence, source or None)
    except ApiError as exc:
        return _go(fid, err=exc.message)
    db.commit()
    _regen_all(db)
    return _go(fid, msg="Crossover saved. Its parts now play together.")


@router.post("/franchises/{fid}/crossover/{eid}/delete")
def franchise_crossover_delete(fid: str, eid: str, request: Request, db: Session = Depends(get_db)):
    from app.models import CrossoverEvent

    if _owner(request, db) is None:
        return RedirectResponse("/admin/login", status_code=303)
    ev = db.get(CrossoverEvent, eid)
    if ev is not None:
        db.delete(ev)
        db.commit()
        _regen_all(db)
    return _go(fid, msg="Crossover removed")


@router.post("/franchises/{fid}/story")
def franchise_story(fid: str, request: Request, lines: str = Form(""), source: str = Form(""),
                    confidence: str = Form("likely"), clear: str = Form(""), db: Session = Depends(get_db)):
    if _owner(request, db) is None:
        return RedirectResponse("/admin/login", status_code=303)
    if clear:
        old = chronology.story_ordering(db, "franchise", fid)
        if old is not None:
            db.delete(old)
            db.commit()
            _regen_all(db)
        return _go(fid, msg="Story order removed")
    if confidence not in ("confirmed", "likely", "estimated"):
        confidence = "likely"
    try:
        ordering, unmatched = chronology.import_story(db, "franchise", fid, lines, source or None, confidence)
    except ApiError as exc:
        return _go(fid, err=exc.message)
    db.commit()
    _regen_all(db)
    note = f" {len(unmatched)} lines didn't match: " + "; ".join(unmatched[:5]) if unmatched else ""
    return _go(fid, msg=f"Story order saved with {len(ordering.entries)} episodes.{note}")


@router.post("/franchises/{fid}/move")
def franchise_move(fid: str, request: Request, episode_id: str = Form(...), after_id: str = Form(""),
                   reason: str = Form(""), db: Session = Depends(get_db)):
    if _owner(request, db) is None:
        return RedirectResponse("/admin/login", status_code=303)
    try:
        chronology.move(db, "franchise", fid, episode_id, after_id or None, reason or None)
    except ApiError as exc:
        return _go(fid, err=exc.message)
    db.commit()
    _regen_all(db)
    return _go(fid, msg="Moved. Corrections apply on top of the computed order.")


@router.post("/franchises/{fid}/corrections/clear")
def franchise_corrections_clear(fid: str, request: Request, db: Session = Depends(get_db)):
    from app.models import ChronologyCorrection

    if _owner(request, db) is None:
        return RedirectResponse("/admin/login", status_code=303)
    for c in db.scalars(select(ChronologyCorrection).where(ChronologyCorrection.scope_type == "franchise",
                                                          ChronologyCorrection.scope_id == fid)):
        db.delete(c)
    db.commit()
    _regen_all(db)
    return _go(fid, msg="Your moves were undone")


@router.post("/franchises/{fid}/members")
def franchise_member(fid: str, request: Request, show_id: str = Form(...), action: str = Form("add"), db: Session = Depends(get_db)):
    from app.models import Franchise, FranchiseMembership

    if _owner(request, db) is None:
        return RedirectResponse("/admin/login", status_code=303)
    f = db.get(Franchise, fid)
    if f is None:
        return _go(err="Franchise not found")
    existing = next((m for m in f.members if m.show_id == show_id), None)
    if action == "remove" and existing:
        f.members.remove(existing)
    elif action == "add" and not existing:
        f.members.append(FranchiseMembership(show_id=show_id))
    db.commit()
    _regen_all(db)
    return _go(fid, msg="Shows updated")


@router.post("/franchises/{fid}/delete")
def franchise_delete(fid: str, request: Request, db: Session = Depends(get_db)):
    from app.models import ChannelItem, Franchise

    if _owner(request, db) is None:
        return RedirectResponse("/admin/login", status_code=303)
    f = db.get(Franchise, fid)
    if f is not None:
        for item in db.scalars(select(ChannelItem).where(ChannelItem.source_type == "franchise", ChannelItem.source_id == f.id)):
            db.delete(item)
        db.delete(f)
        db.commit()
        _regen_all(db)
    return _go(msg="Franchise deleted")


def _regen_all(db: Session) -> None:
    """Chronology changes can move what plays next in any channel: re-plan future blocks (tonight's stays)."""
    from app.models import Channel
    from app.services import engine

    for ch in db.scalars(select(Channel)):
        engine.regenerate_channel(db, ch)
    db.commit()


# ---------- start a channel item from a chosen episode ----------
def _ep_label(db: Session, ep, with_show: bool) -> str:
    from app.models import Show

    code = f"S{ep.season_number:02d}E{ep.episode_number:02d}" if ep.episode_number is not None else f"S{ep.season_number:02d} special"
    return f"{db.get(Show, ep.show_id).title} {code}" if with_show else code


def _item_shows(db: Session, item) -> list:
    from app.models import Franchise, Show

    if item.source_type == "franchise":
        f = db.get(Franchise, item.source_id)
        return [db.get(Show, m.show_id) for m in f.members] if f else []
    s = db.get(Show, item.source_id)
    return [s] if s else []


@router.get("/channels", response_class=HTMLResponse)
def channels_page(request: Request, db: Session = Depends(get_db), msg: str | None = None, err: str | None = None):
    from app.models import Channel, Franchise
    from app.services import engine

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    rows = []
    profiles = db.scalars(select(Profile).where(Profile.user_id == owner.id, Profile.deleted_at.is_(None))).all()
    for p in profiles:
        for ch in db.scalars(select(Channel).where(Channel.profile_id == p.id).order_by(Channel.name)):
            items = []
            for it in sorted(ch.items, key=lambda i: i.position):
                if engine.is_youtube(it):
                    continue
                shows = _item_shows(db, it)
                if not shows:
                    continue
                cur = engine.ensure_cursor(db, it, p.id)
                if cur.finished:
                    nxt = "All caught up"
                elif cur.next_episode_id:
                    nxt = _ep_label(db, db.get(Episode, cur.next_episode_id), len(shows) > 1)
                else:
                    nxt = "From the start"
                title = db.get(Franchise, it.source_id).name if it.source_type == "franchise" else shows[0].title
                items.append({"item": it, "title": title, "next": nxt, "multi": len(shows) > 1, "example": shows[0].title})
            rows.append({"channel": ch, "profile": p, "entries": items})
    db.commit()
    return _render(request, "channels.html", rows=rows, many_profiles=len(profiles) > 1, msg=msg, err=err)


@router.post("/channels/{cid}/items/{iid}/start")
def channel_item_start(cid: str, iid: str, request: Request, episode: str = Form(""), db: Session = Depends(get_db)):
    from urllib.parse import quote

    from app.models import Channel, ChannelItem
    from app.services import engine

    def back(msg=None, err=None):
        q = f"?msg={quote(msg)}" if msg else (f"?err={quote(err)}" if err else "")
        return RedirectResponse("/admin/channels" + q, status_code=303)

    owner = _owner(request, db)
    if owner is None:
        return RedirectResponse("/admin/login", status_code=303)
    ch = db.get(Channel, cid)
    item = db.get(ChannelItem, iid)
    profile = db.get(Profile, ch.profile_id) if ch else None
    if ch is None or item is None or item.channel_id != ch.id or profile is None or profile.user_id != owner.id:
        return back(err="Channel not found")
    if engine.is_youtube(item):
        return back(err="YouTube channels always play their newest unwatched videos")
    shows = _item_shows(db, item)
    found, _ = chronology.match_lines(db, shows, episode.strip())
    if not found:
        return back(err=f"Couldn't find \"{episode.strip()}\". Type it like S03E05" + (", with the show name in front" if len(shows) > 1 else ""))
    eps = engine.item_episodes(db, item, profile.id)
    ids = [e.id for e in eps]
    if found[0].id not in ids:
        return back(err="That episode isn't in this channel's order (specials may be turned off)")
    cur = engine.ensure_cursor(db, item, profile.id)
    engine.set_cursor_index(cur, eps, ids.index(found[0].id))
    item.progression_rule_json = {**(item.progression_rule_json or {}), "skip_watched": False}
    db.flush()
    db.refresh(ch)
    engine.regenerate_channel(db, ch, replan_running=True)
    db.commit()
    return back(msg=f"{ch.name}: next up is {_ep_label(db, found[0], len(shows) > 1)}")
