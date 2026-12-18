"""Encryption for credentials kept by the backend (YouTube OAuth client secret and refresh tokens).

The key is derived from the server's secret key (backend/.secret_key or TVSHUFFLE_SECRET_KEY), which never
leaves the PC and is not in source control. Losing that file means reconnecting YouTube, nothing worse."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _fernet() -> Fernet:
    key = hashlib.sha256(b"tvshuffle-credentials:" + get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str | None:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None
