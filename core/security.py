import hashlib
import secrets
from datetime import timedelta
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from core.base_model import utcnow
from core.config import settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return _hasher.verify(hashed_password, password)
    except (VerificationError, InvalidHashError):
        return False


def create_access_token(user_uuid: str) -> str:
    expire = utcnow() + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": user_uuid, "exp": expire}, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> Optional[str]:
    """Returns the user uuid, or None if the token is invalid or expired."""
    try:
        payload = jwt.decode(
            token, settings.jwt_secret, algorithms=["HS256"], options={"require": ["sub", "exp"]}
        )
    except jwt.InvalidTokenError:
        return None
    return payload["sub"]


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
