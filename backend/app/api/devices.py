from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.db import get_db, utcnow
from app.deps import get_admin_user, get_device
from app.errors import ApiError
from app.models import Device, User
from app.schemas import (
    DeviceNetwork,
    PairApproveRequest,
    PairApproveResponse,
    PairPollResponse,
    PairStartRequest,
    PairStartResponse,
)
from app.services import pairing as pairing_service
from app.config import get_settings

router = APIRouter(prefix="/devices", tags=["devices"])


@router.post("/pair/start", response_model=PairStartResponse, status_code=201)
def pair_start(body: PairStartRequest, db: Session = Depends(get_db)) -> PairStartResponse:
    info = body.model_dump(exclude={"platform"}, exclude_none=True)
    pairing, secret = pairing_service.start(db, body.platform, info)
    return PairStartResponse(
        pairing_id=pairing.id,
        code=pairing.code,
        poll_secret=secret,
        expires_at=pairing.expires_at,
        poll_interval_s=get_settings().pairing_poll_interval_seconds,
    )


@router.get("/pair/{pairing_id}", response_model=PairPollResponse, response_model_exclude_none=True)
def pair_poll(pairing_id: str, x_poll_secret: str = Header(...), db: Session = Depends(get_db)) -> PairPollResponse:
    return PairPollResponse(**pairing_service.poll(db, pairing_id, x_poll_secret))


@router.post("/pair/approve", response_model=PairApproveResponse)
def pair_approve(
    body: PairApproveRequest, owner: User = Depends(get_admin_user), db: Session = Depends(get_db)
) -> PairApproveResponse:
    device = pairing_service.approve(db, owner, body.code, body.name)
    return PairApproveResponse(device_id=device.id, platform=device.platform)


@router.post("/me/network", status_code=204)
def report_network(body: DeviceNetwork, me: Device = Depends(get_device), db: Session = Depends(get_db)) -> None:
    """The TV reports its home-network address (used only by Roku Autopilot, when the owner switches it on)."""
    if not body.lan_ip.startswith(("10.", "192.168.", "172.")):
        raise ApiError(422, "validation_error", "Only home-network (private) addresses are accepted")
    me.lan_ip = body.lan_ip
    db.commit()


@router.delete("/{device_id}", status_code=204)
def revoke_device(device_id: str, me: Device = Depends(get_device), db: Session = Depends(get_db)) -> None:
    target = db.get(Device, device_id)
    if target is None or target.user_id != me.user_id:
        raise ApiError(404, "not_found", "Device not found")
    target.revoked_at = utcnow()
    target.token_hash = None
    db.commit()
