from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_device, owned_profile
from app.errors import ApiError
from app.models import Device, Profile, User, UserPreference
from app.schemas import (
    AccountOut,
    DeviceOut,
    MeResponse,
    PinRequest,
    Preferences,
    ProfileCreate,
    ProfileOut,
    ProfileUpdate,
    UnlockResponse,
)
from app.security import hash_secret, verify_secret

router = APIRouter(tags=["profiles"])

MAX_PROFILES = 12


def profile_out(p: Profile) -> ProfileOut:
    return ProfileOut(id=p.id, name=p.name, avatar=p.avatar, is_kids=p.is_kids, timezone=p.timezone, has_pin=bool(p.pin_hash))


def active_profiles(db: Session, user_id: str) -> list[Profile]:
    return list(
        db.scalars(
            select(Profile)
            .where(Profile.user_id == user_id, Profile.deleted_at.is_(None))
            .order_by(Profile.created_at)
        )
    )


@router.get("/me", response_model=MeResponse)
def me(device: Device = Depends(get_device), db: Session = Depends(get_db)) -> MeResponse:
    user = db.get(User, device.user_id)
    return MeResponse(
        account=AccountOut.model_validate(user),
        device=DeviceOut.model_validate(device),
        profiles=[profile_out(p) for p in active_profiles(db, user.id)],
    )


@router.get("/profiles", response_model=list[ProfileOut])
def list_profiles(device: Device = Depends(get_device), db: Session = Depends(get_db)) -> list[ProfileOut]:
    return [profile_out(p) for p in active_profiles(db, device.user_id)]


@router.post("/profiles", response_model=ProfileOut, status_code=201)
def create_profile(body: ProfileCreate, device: Device = Depends(get_device), db: Session = Depends(get_db)) -> ProfileOut:
    if len(active_profiles(db, device.user_id)) >= MAX_PROFILES:
        raise ApiError(409, "limit_reached", f"An account can have at most {MAX_PROFILES} profiles")
    p = Profile(
        user_id=device.user_id,
        name=body.name,
        avatar=body.avatar,
        is_kids=body.is_kids,
        timezone=body.timezone,
        pin_hash=hash_secret(body.pin) if body.pin else None,
    )
    db.add(p)
    db.commit()
    return profile_out(p)


@router.patch("/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(
    profile_id: str, body: ProfileUpdate, device: Device = Depends(get_device), db: Session = Depends(get_db)
) -> ProfileOut:
    p = owned_profile(profile_id, device, db)
    data = body.model_dump(exclude_unset=True)
    if "pin" in data:
        pin = data.pop("pin")
        p.pin_hash = hash_secret(pin) if pin else None
    for key, value in data.items():
        if value is not None:
            setattr(p, key, value)
    db.commit()
    return profile_out(p)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: str, device: Device = Depends(get_device), db: Session = Depends(get_db)) -> None:
    p = owned_profile(profile_id, device, db)
    if len(active_profiles(db, device.user_id)) <= 1:
        raise ApiError(409, "last_profile", "An account must keep at least one profile")
    # Hard delete: cascades remove the profile's preferences, provider links and (later) channels and history.
    db.delete(p)
    db.commit()


@router.post("/profiles/{profile_id}/unlock", response_model=UnlockResponse)
def unlock_profile(
    profile_id: str, body: PinRequest, device: Device = Depends(get_device), db: Session = Depends(get_db)
) -> UnlockResponse:
    p = owned_profile(profile_id, device, db)
    if p.pin_hash is None:
        return UnlockResponse(unlocked=True)
    if not verify_secret(body.pin, p.pin_hash):
        raise ApiError(403, "wrong_pin", "Incorrect PIN")
    return UnlockResponse(unlocked=True)


@router.get("/profiles/{profile_id}/preferences", response_model=Preferences)
def get_preferences(profile_id: str, device: Device = Depends(get_device), db: Session = Depends(get_db)) -> Preferences:
    p = owned_profile(profile_id, device, db)
    return Preferences(values={pref.key: pref.value_json for pref in p.preferences})


@router.put("/profiles/{profile_id}/preferences", response_model=Preferences)
def put_preferences(
    profile_id: str, body: Preferences, device: Device = Depends(get_device), db: Session = Depends(get_db)
) -> Preferences:
    """Merge: keys in the body are set; a key with value null is removed."""
    p = owned_profile(profile_id, device, db)
    existing = {pref.key: pref for pref in p.preferences}
    for key, value in body.values.items():
        if len(key) > 100:
            raise ApiError(422, "validation_error", "Preference keys are limited to 100 characters")
        if value is None:
            if key in existing:
                db.delete(existing[key])
        elif key in existing:
            existing[key].value_json = value
        else:
            db.add(UserPreference(profile_id=p.id, key=key, value_json=value))
    db.commit()
    db.refresh(p)
    return Preferences(values={pref.key: pref.value_json for pref in p.preferences})
