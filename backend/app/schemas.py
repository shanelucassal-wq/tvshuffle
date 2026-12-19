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
    show: str | None = Field(None, description="Set when the episode belongs to another show than the item's "
                             "(franchise items, crossover parts)")
    image_url: str | None = Field(None, description="Episode still (TVmaze), when there is one")


class ShowOut(BaseModel):
    id: str
    title: str
    year_start: int | None
    year_end: int | None
    status: str | None
    network: str | None
    overview: str | None
    poster_url: str | None
    backdrop_url: str | None = Field(None, description="Wide background art, when TVmaze has one")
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
    item_type: Literal["episode", "youtube_video"] = "episode"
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
    source_type: Literal["show", "youtube_channel", "franchise"] = "show"
    source_id: str = Field(description="Show id (in the profile's library), YouTube channel id (followed by the "
                           "profile) or franchise id")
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
    next_video_title: str | None = None
    image_url: str | None = Field(None, description="Poster of the show (first show for a franchise) or YouTube channel art")


class ScheduleIn(BaseModel):
    kind: Literal["nightly", "weekly", "continuous", "anytime"] = "nightly"
    start_time_local: str = Field("20:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    days_of_week: int = Field(127, ge=1, le=127, description="Bitmask: Mon=1, Tue=2, Wed=4, Thu=8, Fri=16, Sat=32, Sun=64")
    block_duration_minutes: int | None = Field(None, ge=15, le=1440)
    transition_seconds: int = Field(60, ge=0, le=600)


class ScheduleUpdate(BaseModel):
    kind: Literal["nightly", "weekly", "continuous", "anytime"] | None = None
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
    type: Literal["episode", "youtube_video"]
    id: str
    show_id: str = Field(description="Show id, or YouTube channel id for videos")
    show: str = Field(description="Show title, or YouTube channel title for videos")
    season: int | None
    episode: int | None
    title: str | None
    runtime_minutes: int | None
    provider: str | None
    provider_name: str | None
    youtube_video_id: str | None = None
    thumbnail_url: str | None = Field(None, description="Episode still or video thumbnail (16:9)")
    poster_url: str | None = Field(None, description="Show poster (2:3), episodes only")
    backdrop_url: str | None = Field(None, description="Show background art (16:9), episodes only")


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
    anytime: bool = Field(False, description="The channel has no set time: show this as 'next', not a clock time")
    binge: bool = Field(False, description="Part of a binge (Binge mode): show a 'Stop binge' choice")


class Guide(BaseModel):
    slots: list[Slot]


# ---------- playback ----------
class PlaybackPlan(BaseModel):
    type: Literal["in_app", "deep_link", "open_app", "manual"]
    android_package: str | None = None
    youtube_video_id: str | None = Field(None, description="For in_app YouTube playback with the official embedded player")
    uri: str | None = Field(None, description="For deep_link: the service's own web address for the show or episode, "
                            "opened in android_package. Older apps ignore deep_link plans and use the next plan.")
    link_level: Literal["episode", "series"] | None = Field(None, description="For deep_link: what the link points at")
    verified: bool = False
    instructions: dict[str, Any] | None = None


class PlaybackResolve(BaseModel):
    plans: list[PlaybackPlan]
    capability_summary: str


class SessionStart(BaseModel):
    item_type: Literal["episode", "youtube_video"] | None = Field(None, description="Detected from item_id when omitted")
    item_id: str
    slot_id: str | None = None
    plan_type: Literal["in_app", "deep_link", "open_app", "manual"]


class SessionOut(BaseModel):
    session_id: str


class SessionOutcome(BaseModel):
    outcome: Literal["completed", "partial", "abandoned"]
    reported_by: Literal["user", "player"] = Field("user", description="'player' when TVShuffle's own player saw the video end")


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


# ---------- Roku Autopilot ----------
class DeviceNetwork(BaseModel):
    lan_ip: str = Field(pattern=r"^\d{1,3}(\.\d{1,3}){3}$", description="The TV's IPv4 address on the home network")


class RemoteLaunchIn(BaseModel):
    slot_id: str
    device_id: str | None = Field(None, description="Phone app only: which of the owner's Rokus to open it on "
                                  "(a Roku calling this always means itself)")


class RemoteLaunchOut(BaseModel):
    session_id: str
    title: str
    text: str


# ---------- YouTube ----------
class YouTubeStatus(BaseModel):
    configured: bool = Field(description="The owner has added a Google OAuth client on the admin page")
    connected: bool
    follows: int
    last_checked: datetime | None
    quota_note: str


class YouTubeSignInStart(BaseModel):
    user_code: str
    verification_url: str
    expires_in: int
    interval: int


class YouTubeSignInPoll(BaseModel):
    status: Literal["pending", "connected", "denied", "expired"]


class YouTubeChannelOut(BaseModel):
    id: str
    youtube_id: str
    title: str
    thumbnail_url: str | None
    followed: bool


class YouTubeFollowIn(BaseModel):
    youtube_id: str | None = Field(None, description="Channel id (UC...)")
    handle: str | None = Field(None, description="Channel handle, e.g. @veritasium")


class YouTubeFollowUpdate(BaseModel):
    sort_order: Literal["newest", "oldest"] | None = None
    exclude_shorts: bool | None = None
    max_videos: int | None = Field(None, ge=1, le=50)
    active: bool | None = None
    priority: int | None = Field(None, ge=0, le=1000)


class YouTubeFollowOut(BaseModel):
    id: str
    channel: YouTubeChannelOut
    sort_order: str
    exclude_shorts: bool
    max_videos: int
    active: bool
    priority: int
    last_checked: datetime | None
    queued: int


class YouTubeVideoOut(BaseModel):
    id: str
    youtube_id: str
    title: str
    channel_id: str
    channel: str
    published_at: datetime
    duration_seconds: int | None
    is_short: bool
    thumbnail_url: str | None
    status: Literal["unwatched", "started", "in_progress", "completed", "skipped"] = "unwatched"


class YouTubeProgress(BaseModel):
    status: Literal["started", "completed", "skipped", "unwatched"]


class YouTubeRefreshOut(BaseModel):
    new_videos: int


# ---------- Phase 4: franchises ----------
class FranchiseShow(BaseModel):
    id: str
    title: str


class FranchiseOut(BaseModel):
    id: str
    name: str
    description: str | None
    shows: list[FranchiseShow]
    episode_count: int
    crossover_count: int
    has_story_order: bool


class FranchiseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    show_ids: list[str] = Field(min_length=1)


class FranchiseOrderEntry(BaseModel):
    position: int
    episode: EpisodeBrief
    confidence: Literal["confirmed", "likely", "estimated"]
    note: str | None
    crossover: str | None
    watched: bool
