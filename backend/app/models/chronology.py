"""Franchise chronology (Phase 4): connected shows, crossover events, story orders and manual corrections.

Everything here is data, not code: no franchise is hard-coded. The order TVShuffle plays is computed by
app.services.chronology from (1) broadcast timestamps, (2) crossover events, which keep their parts together,
(3) an optional story ordering, and (4) the owner's corrections, applied last. Every placement carries a
confidence (confirmed / likely / estimated) and, where it came from outside TVShuffle, a source note."""

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import TimestampedBase
from app.models.enums import CONFIDENCE, MEMBER_ROLES, ORDER_SCOPES, check_in


class Franchise(TimestampedBase):
    """A group of connected shows, e.g. three shows that share characters and crossovers. Shared by all profiles."""

    __tablename__ = "franchises"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    members: Mapped[list["FranchiseMembership"]] = relationship(
        back_populates="franchise", cascade="all, delete-orphan", order_by="FranchiseMembership.created_at")


class FranchiseMembership(TimestampedBase):
    __tablename__ = "franchise_memberships"
    __table_args__ = (UniqueConstraint("franchise_id", "show_id"), check_in("role", MEMBER_ROLES))

    franchise_id: Mapped[str] = mapped_column(ForeignKey("franchises.id", ondelete="CASCADE"), nullable=False)
    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(10), default="core", nullable=False)

    franchise: Mapped[Franchise] = relationship(back_populates="members")


class CrossoverEvent(TimestampedBase):
    """Episodes (usually of different shows) that tell one story. Parts play together, in part order.
    An episode may belong to several events, and an event to no franchise (a one-off crossover)."""

    __tablename__ = "crossover_events"
    __table_args__ = (check_in("confidence", CONFIDENCE),)

    franchise_id: Mapped[str | None] = mapped_column(ForeignKey("franchises.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(String(10), default="likely", nullable=False)
    source_ref: Mapped[str | None] = mapped_column(Text)

    parts: Mapped[list["CrossoverPart"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", order_by="CrossoverPart.part_number")


class CrossoverPart(TimestampedBase):
    __tablename__ = "crossover_parts"
    __table_args__ = (UniqueConstraint("crossover_event_id", "episode_id"),)

    crossover_event_id: Mapped[str] = mapped_column(ForeignKey("crossover_events.id", ondelete="CASCADE"), nullable=False)
    episode_id: Mapped[str] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False, index=True)
    part_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # Required parts are pulled into a channel that plays only one of the shows, so the story isn't cut short.
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    event: Mapped[CrossoverEvent] = relationship(back_populates="parts")


class Ordering(TimestampedBase):
    """A story (in-universe) order for a show or a franchise, imported from a list the owner pasted."""

    __tablename__ = "orderings"
    __table_args__ = (UniqueConstraint("scope_type", "scope_id", "kind"), check_in("scope_type", ORDER_SCOPES))

    scope_type: Mapped[str] = mapped_column(String(10), nullable=False)
    scope_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), default="story", nullable=False)
    source_description: Mapped[str | None] = mapped_column(Text)

    entries: Mapped[list["OrderingEntry"]] = relationship(
        back_populates="ordering", cascade="all, delete-orphan", order_by="OrderingEntry.position")


class OrderingEntry(TimestampedBase):
    __tablename__ = "ordering_entries"
    __table_args__ = (UniqueConstraint("ordering_id", "episode_id"), check_in("confidence", CONFIDENCE))

    ordering_id: Mapped[str] = mapped_column(ForeignKey("orderings.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[float] = mapped_column(Float, nullable=False)
    episode_id: Mapped[str] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False)
    confidence: Mapped[str] = mapped_column(String(10), default="likely", nullable=False)
    note: Mapped[str | None] = mapped_column(Text)

    ordering: Mapped[Ordering] = relationship(back_populates="entries")


class ChronologyCorrection(TimestampedBase):
    """The owner moved an episode: it now plays right after after_episode_id (NULL = first). Applied in the order
    made, on top of the computed order, so they survive refreshes of episode data."""

    __tablename__ = "chronology_corrections"
    __table_args__ = (check_in("scope_type", ORDER_SCOPES),)

    scope_type: Mapped[str] = mapped_column(String(10), nullable=False)
    scope_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    episode_id: Mapped[str] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False)
    after_episode_id: Mapped[str | None] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    reason: Mapped[str | None] = mapped_column(Text)
