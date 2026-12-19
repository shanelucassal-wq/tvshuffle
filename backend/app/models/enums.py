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

CHRONOLOGY_MODES = ("broadcast", "story", "franchise")
LIBRARY_STATUSES = ("active", "paused", "removed")
ITEM_TYPES = ("episode", "youtube_video")
HISTORY_STATUSES = ("started", "in_progress", "completed", "skipped")
HISTORY_SOURCES = ("player_reported", "user_confirmed", "inferred")
ROTATION_RULES = ("round_robin", "block", "fill_to_duration")
CHANNEL_STATUSES = ("active", "paused")
SOURCE_TYPES = ("show", "youtube_channel", "franchise")
CONFIDENCE = ("confirmed", "likely", "estimated")
MEMBER_ROLES = ("core", "spinoff", "related")
ORDER_SCOPES = ("show", "franchise")
YT_ORDERS = ("newest", "oldest")
SCHEDULE_KINDS = ("nightly", "weekly", "continuous", "anytime")
SLOT_STATES = ("planned", "playing", "completed", "skipped")
PLAN_TYPES = ("in_app", "deep_link", "open_app", "manual")
SESSION_OUTCOMES = ("completed", "partial", "abandoned", "unknown")
