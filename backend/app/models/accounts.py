"""Users, profiles, devices, pairing and preferences."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import TimestampedBase
from app.models.enums import PLATFORMS, check_in


class User(TimestampedBase):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # TVShuffle account password only. Streaming-service passwords are never stored anywhere.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    profiles: Mapped[list["Profile"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="Profile.created_at"
    )
    devices: Mapped[list["Device"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Profile(TimestampedBase):
    __tablename__ = "profiles"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    avatar: Mapped[str | None] = mapped_column(String(60))
    pin_hash: Mapped[str | None] = mapped_column(String(255))
    is_kids: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="America/New_York", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="profiles")
    preferences: Mapped[list["UserPreference"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class Device(TimestampedBase):
    __tablename__ = "devices"
    __table_args__ = (check_in("platform", PLATFORMS),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(120))
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str | None] = mapped_column(String(120))
    os_version: Mapped[str | None] = mapped_column(String(60))
    app_version: Mapped[str | None] = mapped_column(String(30))
    # SHA-256 of the bearer token. The token itself is shown to the TV once and never stored.
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Home-network address the TV reports, used only by Roku Autopilot (the PC acting as the Roku's remote).
    lan_ip: Mapped[str | None] = mapped_column(String(45))
    # Roku Autopilot, switched on by the owner on the admin page. Off by default.
    autopilot: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default="0")

    user: Mapped[User] = relationship(back_populates="devices")


class PairingCode(TimestampedBase):
    __tablename__ = "pairing_codes"
    __table_args__ = (check_in("platform", PLATFORMS),)

    code: Mapped[str] = mapped_column(String(12), index=True, nullable=False)
    # The TV must present this secret when polling, so knowing the short code alone is not enough.
    poll_secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    device_info_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    token_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserPreference(TimestampedBase):
    __tablename__ = "user_preferences"
    __table_args__ = (UniqueConstraint("profile_id", "key"),)

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    value_json: Mapped[object] = mapped_column(JSON, nullable=True)

    profile: Mapped[Profile] = relationship(back_populates="preferences")
