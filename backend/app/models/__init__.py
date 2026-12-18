"""Import every model so Base.metadata is complete (used by Alembic and tests)."""

from app.models.accounts import Device, PairingCode, Profile, User, UserPreference
from app.models.providers import Provider, ProviderAccount, ProviderCapability, ProviderLinkTemplate

__all__ = [
    "Device",
    "PairingCode",
    "Profile",
    "Provider",
    "ProviderAccount",
    "ProviderCapability",
    "ProviderLinkTemplate",
    "User",
    "UserPreference",
]
