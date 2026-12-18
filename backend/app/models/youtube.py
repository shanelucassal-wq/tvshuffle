"""YouTube programming source: channels a profile follows, their uploads, and app-level settings.

Watched state for videos lives in viewing_history (item_type 'youtube_video'). YouTube's API does not expose
a user's watch history, so TVShuffle only knows about videos played or marked inside TVShuffle."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import TimestampedBase
from app.models.enums import YT_ORDERS, check_in


class AppSetting(TimestampedBase):
    """Server-wide settings entered on the admin page. Secret values are stored encrypted (app.crypto)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class StoredSecret(TimestampedBase):
    """Encrypted credential (e.g. a YouTube refresh token). Referenced by provider_accounts.oauth_token_ref."""

    __tablename__ = "stored_secrets"

    ciphertext: Mapped[str] = mapped_column(Text, nullable=False)


class YouTubeChannel(TimestampedBase):
    __tablename__ = "youtube_channels"

    youtube_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)  # UC...
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500))
    uploads_playlist_id: Mapped[str | None] = mapped_column(String(40))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class YouTubeVideo(TimestampedBase):
    __tablename__ = "youtube_videos"
    __table_args__ = (Index("ix_youtube_videos_channel_published", "channel_id", "published_at"),)

    youtube_id: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    channel_id: Mapped[str] = mapped_column(ForeignKey("youtube_channels.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    # Estimated: the API has no Shorts flag, so a video of 3 minutes or less is treated as a Short.
    is_short: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_live: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    embeddable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500))

    channel: Mapped[YouTubeChannel] = relationship()

    @property
    def runtime_minutes(self) -> int | None:
        """Rounded up so the schedule never under-estimates a video."""
        return None if self.duration_seconds is None else max(1, -(-self.duration_seconds // 60))


class YouTubeFollow(TimestampedBase):
    """A YouTube channel a profile has chosen for TVShuffle, with its queue rules."""

    __tablename__ = "youtube_follows"
    __table_args__ = (UniqueConstraint("profile_id", "channel_id"), check_in("sort_order", YT_ORDERS))

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    channel_id: Mapped[str] = mapped_column(ForeignKey("youtube_channels.id", ondelete="CASCADE"), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # lower plays first
    sort_order: Mapped[str] = mapped_column(String(10), default="newest", nullable=False)
    exclude_shorts: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_videos: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    channel: Mapped[YouTubeChannel] = relationship()
