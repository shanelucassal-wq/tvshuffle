"""Channels, schedules, materialized slots, viewing history and playback sessions."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import TimestampedBase
from app.models.enums import (
    CHANNEL_STATUSES,
    CHRONOLOGY_MODES,
    HISTORY_SOURCES,
    HISTORY_STATUSES,
    ITEM_TYPES,
    PLAN_TYPES,
    ROTATION_RULES,
    SCHEDULE_KINDS,
    SESSION_OUTCOMES,
    SLOT_STATES,
    SOURCE_TYPES,
    check_in,
)


class Channel(TimestampedBase):
    __tablename__ = "channels"
    __table_args__ = (check_in("rotation_rule", ROTATION_RULES), check_in("status", CHANNEL_STATUSES))

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    rotation_rule: Mapped[str] = mapped_column(String(20), default="round_robin", nullable=False)
    rotation_params_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)

    items: Mapped[list["ChannelItem"]] = relationship(
        back_populates="channel", cascade="all, delete-orphan", order_by="ChannelItem.position"
    )
    schedules: Mapped[list["Schedule"]] = relationship(back_populates="channel", cascade="all, delete-orphan")


class ChannelItem(TimestampedBase):
    __tablename__ = "channel_items"
    __table_args__ = (
        check_in("source_type", SOURCE_TYPES),
        check_in("chronology_mode", CHRONOLOGY_MODES),
        check_in("status", CHANNEL_STATUSES),
    )

    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), default="show", nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    chronology_mode: Mapped[str] = mapped_column(String(12), default="broadcast", nullable=False)
    weight: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    block_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(10), default="active", nullable=False)
    # e.g. {"skip_watched": true}
    progression_rule_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    channel: Mapped[Channel] = relationship(back_populates="items")
    cursor: Mapped["Cursor | None"] = relationship(back_populates="channel_item", cascade="all, delete-orphan", uselist=False)


class Cursor(TimestampedBase):
    """Where a channel item is in its show: the next episode to play. Null episode = finished."""

    __tablename__ = "cursors"

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    channel_item_id: Mapped[str] = mapped_column(
        ForeignKey("channel_items.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    next_episode_id: Mapped[str | None] = mapped_column(ForeignKey("episodes.id", ondelete="SET NULL"))
    finished: Mapped[bool] = mapped_column(default=False, nullable=False)

    channel_item: Mapped[ChannelItem] = relationship(back_populates="cursor")


class Schedule(TimestampedBase):
    __tablename__ = "schedules"
    __table_args__ = (check_in("kind", SCHEDULE_KINDS),)

    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(12), default="nightly", nullable=False)
    start_time_local: Mapped[str] = mapped_column(String(5), default="20:00", nullable=False)  # "HH:MM"
    # Bitmask, Monday = 1 ... Sunday = 64. 127 = every day.
    days_of_week: Mapped[int] = mapped_column(Integer, default=127, nullable=False)
    # Optional cap on the block length; when set, rotation keeps cycling until the block is full.
    block_duration_minutes: Mapped[int | None] = mapped_column(Integer)
    transition_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    paused_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    generation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    channel: Mapped[Channel] = relationship(back_populates="schedules")


class ScheduleItem(TimestampedBase):
    """One materialized slot. Past and acted-on slots are history; future planned slots are regenerated."""

    __tablename__ = "schedule_items"
    __table_args__ = (
        check_in("item_type", ITEM_TYPES),
        check_in("state", SLOT_STATES),
        Index("ix_schedule_items_window", "schedule_id", "starts_at"),
    )

    schedule_id: Mapped[str] = mapped_column(ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False)
    channel_item_id: Mapped[str | None] = mapped_column(ForeignKey("channel_items.id", ondelete="SET NULL"))
    block_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at_estimated: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    item_type: Mapped[str] = mapped_column(String(15), default="episode", nullable=False)
    item_id: Mapped[str] = mapped_column(String(36), nullable=False)
    state: Mapped[str] = mapped_column(String(10), default="planned", nullable=False)
    generation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ViewingHistory(TimestampedBase):
    __tablename__ = "viewing_history"
    __table_args__ = (
        check_in("item_type", ITEM_TYPES),
        check_in("status", HISTORY_STATUSES),
        check_in("source", HISTORY_SOURCES),
        Index("ix_viewing_history_item", "profile_id", "item_type", "item_id"),
    )

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False)
    item_type: Mapped[str] = mapped_column(String(15), nullable=False)
    item_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    watched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    platform: Mapped[str | None] = mapped_column(String(20))
    channel_id: Mapped[str | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    schedule_item_id: Mapped[str | None] = mapped_column(ForeignKey("schedule_items.id", ondelete="SET NULL"))


class PlaybackSession(TimestampedBase):
    __tablename__ = "playback_sessions"
    __table_args__ = (
        check_in("plan_type", PLAN_TYPES),
        check_in("outcome", SESSION_OUTCOMES),
        check_in("item_type", ITEM_TYPES),
    )

    profile_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True, nullable=False)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    schedule_item_id: Mapped[str | None] = mapped_column(ForeignKey("schedule_items.id", ondelete="SET NULL"))
    item_type: Mapped[str] = mapped_column(String(15), nullable=False)
    item_id: Mapped[str] = mapped_column(String(36), nullable=False)
    plan_type: Mapped[str] = mapped_column(String(10), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(10))
