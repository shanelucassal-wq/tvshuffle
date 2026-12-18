"""Enumerations stored as TEXT with CHECK constraints (portable across SQLite and PostgreSQL)."""

from sqlalchemy import CheckConstraint

PLATFORMS = ("android_tv", "google_tv", "roku", "web")
TV_PLATFORMS = ("android_tv", "google_tv", "roku")
PROVIDER_KINDS = ("subscription_streaming", "youtube", "live_tv", "local")
CONNECTION_TYPES = ("declared", "oauth")
LINK_LEVELS = ("app", "show", "episode")
LINK_STATUSES = ("unverified", "verified", "broken")
# Capability values. "policy_no" = technically possible but forbidden by platform or provider rules.
CAPABILITY_LEVELS = ("yes", "partial", "unverified", "no", "policy_no")


def check_in(column: str, values: tuple[str, ...], name: str | None = None) -> CheckConstraint:
    quoted = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({quoted})", name=name or f"{column}_valid")
