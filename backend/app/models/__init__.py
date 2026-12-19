"""Import every model so Base.metadata is complete (used by Alembic and tests)."""

from app.models.accounts import Device, PairingCode, Profile, User, UserPreference
from app.models.library import Episode, LibraryEntry, Season, Show
from app.models.programming import (
    Channel,
    ChannelItem,
    Cursor,
    PlaybackSession,
    Schedule,
    ScheduleItem,
    ViewingHistory,
)
from app.models.youtube import AppSetting, StoredSecret, YouTubeChannel, YouTubeFollow, YouTubeVideo
from app.models.chronology import (
    ChronologyCorrection,
    CrossoverEvent,
    CrossoverPart,
    Franchise,
    FranchiseMembership,
    Ordering,
    OrderingEntry,
)
from app.models.service_links import RokuLinkTest, ServiceLink
from app.models.providers import Provider, ProviderAccount, ProviderCapability, ProviderLinkTemplate

__all__ = [
    "ChronologyCorrection",
    "CrossoverEvent",
    "CrossoverPart",
    "Franchise",
    "FranchiseMembership",
    "Ordering",
    "OrderingEntry",
    "RokuLinkTest",
    "ServiceLink",
    "Channel",
    "ChannelItem",
    "Cursor",
    "Episode",
    "LibraryEntry",
    "PlaybackSession",
    "Schedule",
    "ScheduleItem",
    "Season",
    "Show",
    "ViewingHistory",
    "Device",
    "PairingCode",
    "Profile",
    "Provider",
    "ProviderAccount",
    "ProviderCapability",
    "ProviderLinkTemplate",
    "User",
    "UserPreference",
    "AppSetting",
    "StoredSecret",
    "YouTubeChannel",
    "YouTubeFollow",
    "YouTubeVideo",
]
