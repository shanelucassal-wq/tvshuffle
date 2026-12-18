from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db, utcnow
from app.deps import get_device, owned_profile
from app.errors import ApiError
from app.models import Device, Provider, ProviderAccount
from app.schemas import CapabilityOut, DeclaredProviders, Platform, ProviderOut

router = APIRouter(tags=["providers"])


def summarize(provider: Provider, cap) -> str:
    """Plain-language description generated from capability data, so clients never hardcode provider behaviour."""
    if cap is None:
        return f"{provider.name}: no information for this device yet."
    if cap.direct_playback == "yes":
        return f"{provider.name}: plays inside TVShuffle, and progress is tracked automatically."
    if cap.deep_link in ("yes", "partial"):
        how = f"TVShuffle opens {provider.name} at the show."
    elif cap.deep_link == "unverified":
        how = f"TVShuffle will try to open {provider.name} (not yet tested on your devices)."
    elif cap.deep_link == "policy_no":
        how = f"TVShuffle can't open {provider.name} on this device; you open it yourself."
    else:
        how = f"You open {provider.name} yourself."
    track = (
        " Progress is tracked automatically."
        if cap.playback_status == "yes"
        else " TVShuffle can't see your progress, so you confirm when you've finished."
    )
    return how + track


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(
    platform: Platform | None = Query(None), _: Device = Depends(get_device), db: Session = Depends(get_db)
) -> list[ProviderOut]:
    providers = db.scalars(select(Provider).options(selectinload(Provider.capabilities)).order_by(Provider.name))
    out = []
    for p in providers:
        caps = [c for c in p.capabilities if platform is None or c.platform == platform]
        caps.sort(key=lambda c: c.platform)
        summary = summarize(p, caps[0] if platform and caps else None) if platform else f"{p.name}"
        out.append(
            ProviderOut(
                slug=p.slug, name=p.name, kind=p.kind,
                capabilities=[CapabilityOut.model_validate(c) for c in caps], summary=summary,
            )
        )
    return out


@router.get("/profiles/{profile_id}/providers", response_model=DeclaredProviders)
def get_declared(profile_id: str, device: Device = Depends(get_device), db: Session = Depends(get_db)) -> DeclaredProviders:
    p = owned_profile(profile_id, device, db)
    rows = db.scalars(
        select(ProviderAccount).where(ProviderAccount.profile_id == p.id, ProviderAccount.is_active.is_(True))
    )
    return DeclaredProviders(provider_slugs=sorted(r.provider.slug for r in rows))


@router.put("/profiles/{profile_id}/providers", response_model=DeclaredProviders)
def put_declared(
    profile_id: str, body: DeclaredProviders, device: Device = Depends(get_device), db: Session = Depends(get_db)
) -> DeclaredProviders:
    """Replace the set of services this profile says it subscribes to. No credentials are involved."""
    p = owned_profile(profile_id, device, db)
    wanted = set(body.provider_slugs)
    providers = {pr.slug: pr for pr in db.scalars(select(Provider).where(Provider.slug.in_(wanted)))}
    unknown = wanted - providers.keys()
    if unknown:
        raise ApiError(422, "unknown_provider", "Unknown provider slugs", {"slugs": sorted(unknown)})
    existing = {a.provider_id: a for a in db.scalars(select(ProviderAccount).where(ProviderAccount.profile_id == p.id))}
    now = utcnow()
    for slug, pr in providers.items():
        acct = existing.get(pr.id)
        if acct is None:
            db.add(ProviderAccount(profile_id=p.id, provider_id=pr.id, connection_type="declared", connected_at=now))
        elif not acct.is_active:
            acct.is_active, acct.connected_at, acct.disconnected_at = True, now, None
    wanted_ids = {pr.id for pr in providers.values()}
    for pid, acct in existing.items():
        if pid not in wanted_ids and acct.is_active and acct.connection_type == "declared":
            acct.is_active, acct.disconnected_at = False, now
    db.commit()
    return get_declared(profile_id, device, db)
