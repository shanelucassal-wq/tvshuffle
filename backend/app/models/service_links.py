"""Service links: the streaming service's own ID for a show or an episode, pasted by the owner on the admin page.

Roku Autopilot sends the ID to the service's Roku app (ECP launch contentId + mediaType); Android gets the saved
address as a deep_link plan from /playback/resolve. IDs are facts about the catalogue, so they are shared by all profiles."""

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import TimestampedBase
from app.models.enums import check_in

ROKU_TEST_RESULTS = ("exact_episode", "wrong_episode", "series_started", "show_page", "app_home", "nothing")
LINK_KINDS = ("episode", "series", "app", "youtube_live", "youtube_short")


class ServiceLink(TimestampedBase):
    """A show-level link (episode_id NULL, sent as mediaType=series) or an episode-level link (mediaType=episode)."""

    __tablename__ = "service_links"

    show_id: Mapped[str] = mapped_column(ForeignKey("shows.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_id: Mapped[str] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    episode_id: Mapped[str | None] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(Text, nullable=False)
    content_id: Mapped[str] = mapped_column(String(255), nullable=False)


class RokuLinkTest(TimestampedBase):
    """What the owner saw on the Roku after a test launch from the admin page (feeds PROVIDER-CAPABILITIES.md)."""

    __tablename__ = "roku_link_tests"
    __table_args__ = (check_in("result", ROKU_TEST_RESULTS), check_in("link_kind", LINK_KINDS))

    provider_slug: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    link_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    content_id: Mapped[str | None] = mapped_column(String(255))
    result: Mapped[str | None] = mapped_column(String(16))  # None until the owner answers
