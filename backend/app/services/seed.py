"""Idempotent loading of reference data (providers and capabilities) from app/data/providers.json."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Provider, ProviderCapability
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
        rows.append({"slug": p["slug"], "name": p["name"], "kind": p["kind"], "capabilities": caps})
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
    db.commit()
    return changed
