import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    return password_hasher.verify(plain_password, hashed_password)


def create_token(
    subject: str,
    token_type: str,
    expires_delta: timedelta,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[str, str, datetime]:
    """Create a signed JWT and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + expires_delta
    jti = str(uuid4())
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires_at


def create_access_token(user_id: str) -> tuple[str, str, datetime]:
    settings = get_settings()
    return create_token(
        subject=user_id,
        token_type="access",
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: str) -> tuple[str, str, datetime]:
    settings = get_settings()
    return create_token(
        subject=user_id,
        token_type="refresh",
        expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token."""
    settings = get_settings()
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )


class TokenRevocationStore:
    """Tracks revoked JWT JTIs using Redis when available or in-memory fallback."""

    def __init__(self) -> None:
        self._memory_revoked: dict[str, float] = {}
        self._lock = asyncio.Lock()
        self._redis = None

    async def _get_redis(self):
        settings = get_settings()
        if not settings.REDIS_URL:
            return None
        if self._redis is None:
            try:
                import redis.asyncio as aioredis

                self._redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
                await self._redis.ping()
            except Exception:
                self._redis = None
        return self._redis

    async def revoke(self, jti: str, exp_timestamp: int) -> None:
        now = datetime.now(UTC).timestamp()
        ttl = max(int(exp_timestamp - now), 1)
        redis_client = await self._get_redis()
        if redis_client is not None:
            await redis_client.setex(f"revoked_jti:{jti}", ttl, "1")
            return
        async with self._lock:
            self._cleanup_expired(now)
            self._memory_revoked[jti] = float(exp_timestamp)

    async def is_revoked(self, jti: str) -> bool:
        redis_client = await self._get_redis()
        if redis_client is not None:
            return bool(await redis_client.exists(f"revoked_jti:{jti}"))
        now = datetime.now(UTC).timestamp()
        async with self._lock:
            self._cleanup_expired(now)
            return jti in self._memory_revoked

    def _cleanup_expired(self, now_ts: float) -> None:
        expired = [k for k, exp in self._memory_revoked.items() if exp <= now_ts]
        for key in expired:
            del self._memory_revoked[key]

    async def clear_memory(self) -> None:
        async with self._lock:
            self._memory_revoked.clear()


token_revocation_store = TokenRevocationStore()


class CredentialCipher:
    """Symmetric Fernet encryption for storing sensitive API credentials at rest."""

    def __init__(self) -> None:
        key = get_settings().ENCRYPTION_KEY
        self._fernet = Fernet(key.encode("utf-8") if isinstance(key, str) else key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Unable to decrypt credential with configured key.") from exc
