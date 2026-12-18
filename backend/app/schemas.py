"""Request and response models. These define the public contract exported to shared/openapi.yaml."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Platform = Literal["android_tv", "google_tv", "roku", "web"]
TvPlatform = Literal["android_tv", "google_tv", "roku"]
Capability = Literal["yes", "partial", "unverified", "no", "policy_no"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- branding / system ----------
class Branding(BaseModel):
    name: str
    tagline: str
    colors: dict[str, str]
    logo_url: str | None = None


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    api_version: Literal["v1"]


# ---------- pairing ----------
class PairStartRequest(BaseModel):
    platform: TvPlatform
    model: str | None = Field(None, max_length=120)
    os_version: str | None = Field(None, max_length=60)
    app_version: str | None = Field(None, max_length=30)
    name: str | None = Field(None, max_length=120, description="Friendly name, e.g. 'Living room Roku'")


class PairStartResponse(BaseModel):
    pairing_id: str
    code: str = Field(description="Short code the TV shows on screen for the owner to approve")
    poll_secret: str = Field(description="Secret the TV sends when polling; never shown on screen")
    expires_at: datetime
    poll_interval_s: int


class PairPollResponse(BaseModel):
    status: Literal["pending", "expired", "approved", "consumed"]
    device_token: str | None = Field(None, description="Returned exactly once, on the first poll after approval")
    device_id: str | None = None


class PairApproveRequest(BaseModel):
    code: str = Field(min_length=4, max_length=12)
    name: str | None = Field(None, max_length=120)


class PairApproveResponse(BaseModel):
    device_id: str
    platform: Platform


# ---------- account ----------
class ProfileOut(ORM):
    id: str
    name: str
    avatar: str | None
    is_kids: bool
    timezone: str
    has_pin: bool


class DeviceOut(ORM):
    id: str
    name: str | None
    platform: Platform
    model: str | None
    app_version: str | None
    last_seen_at: datetime | None
    created_at: datetime


class AccountOut(ORM):
    id: str
    display_name: str


class MeResponse(BaseModel):
    account: AccountOut
    device: DeviceOut
    profiles: list[ProfileOut]


class ProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    avatar: str | None = Field(None, max_length=60)
    is_kids: bool = False
    timezone: str = Field("America/New_York", max_length=64)
    pin: str | None = Field(None, pattern=r"^\d{4}$")


class ProfileUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    avatar: str | None = Field(None, max_length=60)
    is_kids: bool | None = None
    timezone: str | None = Field(None, max_length=64)
    pin: str | None = Field(None, pattern=r"^(\d{4})?$", description="4 digits to set, empty string to remove")


class PinRequest(BaseModel):
    pin: str = Field(pattern=r"^\d{4}$")


class UnlockResponse(BaseModel):
    unlocked: bool


class Preferences(BaseModel):
    values: dict[str, Any]


# ---------- providers ----------
class CapabilityOut(ORM):
    platform: Platform
    show_discovery: Capability
    episode_identification: Capability
    availability: Capability
    deep_link: Capability
    direct_playback: Capability
    playback_status: Capability
    resume_position: Capability
    auto_transition: Capability
    auto_return: Capability
    verified_on_device_at: datetime | None
    verified_device_model: str | None
    source_url: str | None
    notes: str | None


class ProviderOut(BaseModel):
    slug: str
    name: str
    kind: str
    capabilities: list[CapabilityOut]
    summary: str = Field(description="Plain-language statement of what TVShuffle can and cannot automate")


class DeclaredProviders(BaseModel):
    provider_slugs: list[str]


# ---------- library ----------
class ShowCandidate(BaseModel):
    source: Literal["tvmaze"]
    external_id: int
    title: str
    year_start: int | None = None
    year_end: int | None = None
    status: str | None = None
    network: str | None = None
    overview: str | None = None
    poster_url: str | None = None
    suggested_provider: str | None = Field(None, description="Best guess from the show's network; the user can change it")
    in_library: bool = False


class CatalogSearch(BaseModel):
    results: list[ShowCandidate]
    attribution: str


class ShowExternalRef(BaseModel):
    source: Literal["tvmaze"] = "tvmaze"
    id: int


class LibraryAdd(BaseModel):
    show_external: ShowExternalRef
    preferred_provider: str | None = Field(None, description="Provider slug; omitted = use the suggestion")
    chronology_mode: Literal["broadcast", "story", "franchise"] = "broadcast"
    include_specials: bool = False


class LibraryUpdate(BaseModel):
    preferred_provider: str | None = None
    chronology_mode: Literal["broadcast", "story", "franchise"] | None = None
    status: Literal["active", "paused"] | None = None
    include_specials: bool | None = None


class EpisodeBrief(BaseModel):
    id: str
    season: int
    episode: int | None
    title: str | None
    runtime_minutes: int | None
    air_date: str | None = None
    is_special: bool = False


class ShowOut(BaseModel):
    id: str
    title: str
    year_start: int | None
    year_end: int | None
    status: str | None
    network: str | None
    overview: str | None
    poster_url: str | None
    episode_count: int


class LibraryEntryOut(BaseModel):
    id: str
    show: ShowOut
    preferred_provider: str | None
    chronology_mode: str
    status: str
    include_specials: bool
    watched_count: int
    next_episode: EpisodeBrief | None


class EpisodeWithStatus(EpisodeBrief):
    overview: str | None = None
    status: Literal["unwatched", "started", "in_progress", "completed", "skipped"]


class SeasonOut(BaseModel):
    season: int
    name: str | None
    episodes: list[EpisodeWithStatus]


class ShowDetail(BaseModel):
    show: ShowOut
    seasons: list[SeasonOut]
    attribution: str


# ---------- history ----------
class HistoryMark(BaseModel):
    item_type: Literal["episode"] = "episode"
    item_id: str
    status: Literal["completed", "skipped", "unwatched"]


class HistoryMarkShowUpTo(BaseModel):
    episode_id: str = Field(description="Mark this episode and every earlier one (broadcast order) as watched")


class HistoryOut(BaseModel):
    id: str
    item_type: str
    item_id: str
    status: str
    source: str
    watched_at: datetime
    platform: str | None
    title: str | None = None


# ---------- channels ----------
class ChannelItemIn(BaseModel):
    source_type: Literal["show"] = "show"
    source_id: str = Field(description="Show id (must be in the profile's library)")
    chronology_mode: Literal["broadcast", "story", "franchise"] = "broadcast"
    weight: int = Field(1, ge=1, le=10)
    block_size: int = Field(1, ge=1, le=20)
    skip_watched: bool = True


class ChannelItemUpdate(BaseModel):
    weight: int | None = Field(None, ge=1, le=10)
    block_size: int | None = Field(None, ge=1, le=20)
    status: Literal["active", "paused"] | None = None
    skip_watched: bool | None = None


class ChannelItemOut(BaseModel):
    id: str
    position: int
    source_type: str
    source_id: str
    title: str
    chronology_mode: str
    weight: int
    block_size: int
    status: str
    skip_watched: bool
    next_episode: EpisodeBrief | None
    finished: bool


class ScheduleIn(BaseModel):
    kind: Literal["nightly", "weekly", "continuous"] = "nightly"
    start_time_local: str = Field("20:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    days_of_week: int = Field(127, ge=1, le=127, description="Bitmask: Mon=1, Tue=2, Wed=4, Thu=8, Fri=16, Sat=32, Sun=64")
    block_duration_minutes: int | None = Field(None, ge=15, le=1440)
    transition_seconds: int = Field(60, ge=0, le=600)


class ScheduleUpdate(BaseModel):
    kind: Literal["nightly", "weekly", "continuous"] | None = None
    start_time_local: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    days_of_week: int | None = Field(None, ge=1, le=127)
    block_duration_minutes: int | None = Field(None, ge=15, le=1440)
    transition_seconds: int | None = Field(None, ge=0, le=600)


class ScheduleOut(BaseModel):
    id: str
    channel_id: str
    kind: str
    start_time_local: str
    days_of_week: int
    block_duration_minutes: int | None
    transition_seconds: int
    paused_from: datetime | None
    paused_until: datetime | None


class PauseRequest(BaseModel):
    until: datetime | None = Field(None, description="Omit to pause until resumed")


class ChannelIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(None, max_length=300)
    rotation_rule: Literal["round_robin", "block", "fill_to_duration"] = "round_robin"
    schedule: ScheduleIn | None = Field(None, description="Optional first schedule; default nightly at 20:00")


class ChannelUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    description: str | None = Field(None, max_length=300)
    rotation_rule: Literal["round_robin", "block", "fill_to_duration"] | None = None
    status: Literal["active", "paused"] | None = None


class ChannelOut(BaseModel):
    id: str
    name: str
    description: str | None
    rotation_rule: str
    status: str
    items: list[ChannelItemOut]
    schedules: list[ScheduleOut]
    next_start: datetime | None


class ReorderRequest(BaseModel):
    item_ids: list[str]


class CursorJump(BaseModel):
    episode_id: str


# ---------- guide / slots ----------
class SlotItem(BaseModel):
    type: Literal["episode"]
    id: str
    show_id: str
    show: str
    season: int
    episode: int | None
    title: str | None
    runtime_minutes: int | None
    provider: str | None
    provider_name: str | None


class Slot(BaseModel):
    id: str
    channel_id: str
    channel: str
    schedule_id: str
    starts_at: datetime
    ends_at_estimated: datetime
    item: SlotItem
    state: str
    order_confidence: Literal["confirmed", "likely", "estimated"] = "confirmed"
    generation: int


class Guide(BaseModel):
    slots: list[Slot]


# ---------- playback ----------
class PlaybackPlan(BaseModel):
    type: Literal["in_app", "deep_link", "open_app", "manual"]
    android_package: str | None = None
    verified: bool = False
    instructions: dict[str, Any] | None = None


class PlaybackResolve(BaseModel):
    plans: list[PlaybackPlan]
    capability_summary: str


class SessionStart(BaseModel):
    item_type: Literal["episode"] = "episode"
    item_id: str
    slot_id: str | None = None
    plan_type: Literal["in_app", "deep_link", "open_app", "manual"]


class SessionOut(BaseModel):
    session_id: str


class SessionOutcome(BaseModel):
    outcome: Literal["completed", "partial", "abandoned"]


class PendingConfirmation(BaseModel):
    session_id: str
    title: str
    slot_id: str | None


class HomeChannel(BaseModel):
    id: str
    name: str
    next_start: datetime | None


class Home(BaseModel):
    now: Slot | None
    up_next: list[Slot]
    continue_watching: list[Slot] = []
    new_youtube: list[dict] = []
    channels: list[HomeChannel]
    pending_confirmation: PendingConfirmation | None
    timezone: str
