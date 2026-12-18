"""Idempotent loading of reference data (providers and capabilities) from app/data/providers.json."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Provider, ProviderCapability, ProviderLinkTemplate
from app.models.enums import TV_PLATFORMS

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "providers.json"


def provider_rows() -> list[dict]:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    rows = []
    for p in data["providers"]:
        caps = {}
        for platform in TV_PLATFORMS:
            caps[platform] = {
                "source_url": None, "notes": None,
                **data["defaults"], **data["platform_defaults"].get(platform, {}),
                **p.get("all", {}), **p.get(platform, {}),
            }
        rows.append({
            "slug": p["slug"], "name": p["name"], "kind": p["kind"], "capabilities": caps,
            "android_package": p.get("android_package"),
            "tvmaze_names": p.get("tvmaze_names", []), "network_hints": p.get("network_hints", []),
        })
    return rows


def seed_providers(db: Session) -> int:
    """Insert or update providers. Never overwrites a capability already verified on a device."""
    changed = 0
    for row in provider_rows():
        provider = db.scalar(select(Provider).where(Provider.slug == row["slug"]))
        if provider is None:
            provider = Provider(slug=row["slug"], name=row["name"], kind=row["kind"])
            db.add(provider)
            db.flush()
            changed += 1
        else:
            provider.name, provider.kind = row["name"], row["kind"]
        existing = {c.platform: c for c in provider.capabilities}
        for platform, values in row["capabilities"].items():
            cap = existing.get(platform)
            if cap is None:
                db.add(ProviderCapability(provider_id=provider.id, platform=platform, **values))
                changed += 1
            elif cap.verified_on_device_at is None:
                for k, v in values.items():
                    setattr(cap, k, v)
        if row["android_package"]:
            for platform in ("android_tv", "google_tv"):
                tpl = db.scalar(select(ProviderLinkTemplate).where(
                    ProviderLinkTemplate.provider_id == provider.id,
                    ProviderLinkTemplate.platform == platform, ProviderLinkTemplate.level == "app"))
                if tpl is None:
                    db.add(ProviderLinkTemplate(provider_id=provider.id, platform=platform, level="app",
                                                package_name=row["android_package"], status="unverified"))
                    changed += 1
                elif tpl.status == "unverified":
                    tpl.package_name = row["android_package"]
    db.commit()
    return changed


def suggest_provider_slug(web_channel: str | None, network: str | None) -> str | None:
    """Best guess at which service streams a show, from TVmaze's webChannel or network name."""
    rows = provider_rows()
    if web_channel:
        for r in rows:
            if web_channel.strip().lower() in (n.lower() for n in r["tvmaze_names"]):
                return r["slug"]
    if network:
        for r in rows:
            if network.strip().lower() in (n.lower() for n in r["network_hints"]):
                return r["slug"]
    return None
