"""Streaming providers and their per-platform capabilities. Capabilities are data, never hardcoded in clients."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import TimestampedBase
from app.models.enums import (
    CAPABILITY_LEVELS,
    CONNECTION_TYPES,
    LINK_LEVELS,
    LINK_STATUSES,
    PLATFORMS,
    PROVIDER_KINDS,
    check_in,
)

CAPABILITY_FIELDS = (
    "show_discovery",
    "episode_identification",
    "availability",
    "deep_link",
    "direct_playback",
    "playback_status",
    "resume_position",
    "auto_transition",
    "auto_return",
)


class Provider(TimestampedBase):
    __tablename__ = "providers"
    __table_args__ = (check_in("kind", PROVIDER_KINDS),)

    slug: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)

    capabilities: Mapped[list["ProviderCapability"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )


class ProviderCapability(TimestampedBase):
    __tablename__ = "provider_capabilities"
    __table_args__ = (
        UniqueConstraint("provider_id", "platform"),
        check_in("platform", PLATFORMS),
        *(check_in(f, CAPABILITY_LEVELS) for f in CAPABILITY_FIELDS),
    )

    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    show_discovery: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    episode_identification: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    availability: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    deep_link: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    direct_playback: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    playback_status: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    resume_position: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    auto_transition: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    auto_return: Mapped[str] = mapped_column(String(12), default="no", nullable=False)
    verified_on_device_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_device_model: Mapped[str | None] = mapped_column(String(120))
    source_url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)

    provider: Mapped[Provider] = relationship(back_populates="capabilities")


class ProviderLinkTemplate(TimestampedBase):
    __tablename__ = "provider_link_templates"
    __table_args__ = (
        check_in("platform", PLATFORMS),
        check_in("level", LINK_LEVELS),
        check_in("status", LINK_STATUSES),
    )

    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    level: Mapped[str] = mapped_column(String(10), nullable=False)
    template: Mapped[str | None] = mapped_column(String(500))
    package_name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(12), default="unverified", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProviderAccount(TimestampedBase):
    """A profile's connection to a provider. 'declared' means the user says they subscribe; no credentials exist."""

    __tablename__ = "provider_accounts"
    __table_args__ = (
        UniqueConstraint("profile_id", "provider_id"),
        check_in("connection_type", CONNECTION_TYPES),
    )

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    connection_type: Mapped[str] = mapped_column(String(10), default="declared", nullable=False)
    # Pointer to an encrypted secret (YouTube, Phase 3). Never a token in plain text.
    oauth_token_ref: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    provider: Mapped[Provider] = relationship()
