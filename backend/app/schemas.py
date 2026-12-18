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
