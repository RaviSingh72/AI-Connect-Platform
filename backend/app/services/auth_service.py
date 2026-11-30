import re
from uuid import UUID, uuid4

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_revocation_store,
    verify_password,
)
from app.db.models.user import User
from app.db.models.workspace import Workspace, WorkspaceMember, WorkspaceMode, WorkspaceRole
from app.schemas.auth import RegisterRequest, TokenResponse, UserResponse
from app.services.audit_service import record_audit_log
from app.services.workspace_defaults import provision_workspace_defaults


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:90]}-{uuid4().hex[:8]}"


async def register_user(
    db: AsyncSession,
    payload: RegisterRequest,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    normalized_email = payload.email.lower().strip()
    existing = await db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    if payload.phone_number:
        existing_phone = await db.scalar(
            select(User).where(User.phone_number == payload.phone_number.strip())
        )
        if existing_phone is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this phone number already exists.",
            )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        hashed_password=hash_password(payload.password),
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    await db.flush()

    ws_name = (payload.personal_workspace_name or f"{user.full_name}'s Personal AI").strip()
    personal_workspace = Workspace(
        name=ws_name,
        slug=_slugify(ws_name),
        mode=WorkspaceMode.PERSONAL,
        owner_id=user.id,
        timezone="Asia/Kolkata",
    )
    db.add(personal_workspace)
    await db.flush()

    membership = WorkspaceMember(
        workspace_id=personal_workspace.id,
        user_id=user.id,
        role=WorkspaceRole.OWNER,
        permissions={"all": True},
        is_active=True,
    )
    db.add(membership)
    await provision_workspace_defaults(
        db,
        workspace_id=personal_workspace.id,
        workspace_name=personal_workspace.name,
        mode=WorkspaceMode.PERSONAL,
    )

    await record_audit_log(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=str(user.id),
        workspace_id=personal_workspace.id,
        user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
        details={"mode": WorkspaceMode.PERSONAL.value},
    )
    await db.commit()
    await db.refresh(user)

    return _issue_token_pair(user, default_workspace_id=personal_workspace.id)


async def authenticate_user(
    db: AsyncSession,
    email: str,
    password: str,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    normalized_email = email.lower().strip()
    user = await db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.hashed_password):
        await record_audit_log(
            db,
            action="user.login_failed",
            resource_type="user",
            resource_id=normalized_email,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    default_ws_id = await db.scalar(
        select(WorkspaceMember.workspace_id)
        .where(WorkspaceMember.user_id == user.id, WorkspaceMember.is_active.is_(True))
        .limit(1)
    )

    await record_audit_log(
        db,
        action="user.logged_in",
        resource_type="user",
        resource_id=str(user.id),
        workspace_id=default_ws_id,
        user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()

    return _issue_token_pair(user, default_workspace_id=default_ws_id)


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenResponse:
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )

    jti = payload.get("jti")
    sub = payload.get("sub")
    exp = payload.get("exp")
    if not jti or not sub or not exp:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token.")

    if await token_revocation_store.is_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked.",
        )

    user = await db.scalar(select(User).where(User.id == UUID(sub)))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer active.",
        )

    # Rotate refresh token by revoking the used JTI
    await token_revocation_store.revoke(jti, int(exp))

    default_ws_id = await db.scalar(
        select(WorkspaceMember.workspace_id)
        .where(WorkspaceMember.user_id == user.id, WorkspaceMember.is_active.is_(True))
        .limit(1)
    )
    return _issue_token_pair(user, default_workspace_id=default_ws_id)


async def logout_tokens(
    db: AsyncSession,
    *,
    user: User,
    access_payload: dict,
    refresh_token: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> None:
    access_jti = access_payload.get("jti")
    access_exp = access_payload.get("exp")
    if access_jti and access_exp:
        await token_revocation_store.revoke(access_jti, int(access_exp))

    if refresh_token:
        try:
            refresh_payload = decode_token(refresh_token)
            if refresh_payload.get("type") == "refresh" and refresh_payload.get("jti"):
                await token_revocation_store.revoke(
                    refresh_payload["jti"], int(refresh_payload["exp"])
                )
        except jwt.PyJWTError:
            pass

    await record_audit_log(
        db,
        action="user.logged_out",
        resource_type="user",
        resource_id=str(user.id),
        user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    await db.commit()


def _issue_token_pair(user: User, *, default_workspace_id: UUID | None) -> TokenResponse:
    settings = get_settings()
    access_token, _, _ = create_access_token(str(user.id))
    refresh_token, _, _ = create_refresh_token(str(user.id))
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
        default_workspace_id=default_workspace_id,
    )
