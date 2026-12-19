"""Shows, seasons, episodes and each profile's library (My Shows)."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import TimestampedBase
from app.models.enums import CHRONOLOGY_MODES, LIBRARY_STATUSES, check_in


class Show(TimestampedBase):
    __tablename__ = "shows"

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    sort_title: Mapped[str] = mapped_column(String(300), nullable=False)
    year_start: Mapped[int | None] = mapped_column(Integer)
    year_end: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str | None] = mapped_column(String(40))
    overview: Mapped[str | None] = mapped_column(Text)
    poster_url: Mapped[str | None] = mapped_column(String(500))
    # Wide background art from TVmaze; "" = looked for, none found (so the artwork backfill skips it).
    backdrop_url: Mapped[str | None] = mapped_column(String(500))
    network: Mapped[str | None] = mapped_column(String(120))
    default_runtime_minutes: Mapped[int | None] = mapped_column(Integer)
    tvmaze_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    tmdb_id: Mapped[int | None] = mapped_column(Integer)
    imdb_id: Mapped[str | None] = mapped_column(String(20))
    tvdb_id: Mapped[int | None] = mapped_column(Integer)
    metadata_source: Mapped[str] = mapped_column(String(20), default="tvmaze", nullable=False)
    metadata_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    episodes: Mapped[list["Episode"]] = relationship(
        back_populates="show", cascade="all, delete-orphan",
        order_by="(Episode.season_number, Episode.episode_number)",
    )


class Season(TimestampedBase):
    __tablename__ = "seasons"
    __table_args__ = (UniqueConstraint("show_id", "season_number"),)

    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), nullable=False)
    season_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(String(200))
    air_date: Mapped[date | None] = mapped_column(Date)


class Episode(TimestampedBase):
    __tablename__ = "episodes"
    __table_args__ = (Index("ix_episodes_show_order", "show_id", "season_number", "episode_number"),)

    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), nullable=False)
    season_id: Mapped[str | None] = mapped_column(ForeignKey("seasons.id", ondelete="SET NULL"))
    season_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # Specials have no episode number in most sources; they sort after regular episodes of their season.
    episode_number: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(String(300))
    overview: Mapped[str | None] = mapped_column(Text)
    runtime_minutes: Mapped[int | None] = mapped_column(Integer)
    image_url: Mapped[str | None] = mapped_column(String(500))  # TVmaze episode still
    original_air_date: Mapped[date | None] = mapped_column(Date)
    airstamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_special: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tvmaze_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    tmdb_id: Mapped[int | None] = mapped_column(Integer)
    imdb_id: Mapped[str | None] = mapped_column(String(20))

    show: Mapped[Show] = relationship(back_populates="episodes")


class LibraryEntry(TimestampedBase):
    """A show in a profile's My Shows, independent of any provider's own watchlist."""

    __tablename__ = "library_entries"
    __table_args__ = (
        UniqueConstraint("profile_id", "show_id"),
        check_in("chronology_mode", CHRONOLOGY_MODES),
        check_in("status", LIBRARY_STATUSES),
    )

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), nullable=False)
    preferred_provider_id: Mapped[str | None] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"))
    chronology_mode: Mapped[str] = mapped_column(String(12), default="broadcast", nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)
    include_specials: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    show: Mapped[Show] = relationship()
    preferred_provider = relationship("Provider")
