import re
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.audit_log import AuditLog
from app.db.models.user import User
from app.db.models.workspace import Workspace, WorkspaceMember, WorkspaceMode, WorkspaceRole
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceMemberAdd,
    WorkspaceMemberResponse,
    WorkspaceMemberUpdate,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from app.services.audit_service import record_audit_log
from app.services.workspace_defaults import provision_workspace_defaults


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:90]}-{uuid4().hex[:8]}"


async def list_user_workspaces(db: AsyncSession, user_id: UUID) -> list[WorkspaceResponse]:
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.is_active.is_(True),
            Workspace.is_active.is_(True),
        )
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    results: list[WorkspaceResponse] = []
    for workspace, role in rows:
        item = WorkspaceResponse.model_validate(workspace)
        item.role = role
        results.append(item)
    return results


async def create_workspace(
    db: AsyncSession,
    *,
    owner: User,
    payload: WorkspaceCreate,
    ip_address: str | None = None,
) -> WorkspaceResponse:
    if payload.mode == WorkspaceMode.PERSONAL:
        existing_personal = await db.scalar(
            select(Workspace).where(
                Workspace.owner_id == owner.id,
                Workspace.mode == WorkspaceMode.PERSONAL,
                Workspace.is_active.is_(True),
            )
        )
        if existing_personal is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Each user can have one active Personal Mode workspace.",
            )

    workspace = Workspace(
        name=payload.name.strip(),
        slug=_slugify(payload.name),
        mode=payload.mode,
        owner_id=owner.id,
        timezone=payload.timezone,
    )
    db.add(workspace)
    await db.flush()

    member = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=owner.id,
        role=WorkspaceRole.OWNER,
        permissions={"all": True},
        is_active=True,
    )
    db.add(member)
    await provision_workspace_defaults(
        db,
        workspace_id=workspace.id,
        workspace_name=workspace.name,
        mode=payload.mode,
    )

    await record_audit_log(
        db,
        action="workspace.created",
        resource_type="workspace",
        resource_id=str(workspace.id),
        workspace_id=workspace.id,
        user_id=owner.id,
        ip_address=ip_address,
        details={"mode": payload.mode.value, "name": workspace.name},
    )
    await db.commit()
    await db.refresh(workspace)

    resp = WorkspaceResponse.model_validate(workspace)
    resp.role = WorkspaceRole.OWNER
    return resp


async def update_workspace(
    db: AsyncSession,
    *,
    workspace: Workspace,
    actor: User,
    payload: WorkspaceUpdate,
    ip_address: str | None = None,
) -> WorkspaceResponse:
    if payload.name is not None:
        workspace.name = payload.name.strip()
    if payload.timezone is not None:
        workspace.timezone = payload.timezone

    await record_audit_log(
        db,
        action="workspace.updated",
        resource_type="workspace",
        resource_id=str(workspace.id),
        workspace_id=workspace.id,
        user_id=actor.id,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceResponse.model_validate(workspace)


async def list_workspace_members(
    db: AsyncSession, workspace_id: UUID
) -> list[WorkspaceMemberResponse]:
    stmt = (
        select(WorkspaceMember)
        .options(selectinload(WorkspaceMember.user))
        .where(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.created_at.asc())
    )
    members = (await db.scalars(stmt)).all()
    return [
        WorkspaceMemberResponse(
            id=m.id,
            workspace_id=m.workspace_id,
            user_id=m.user_id,
            user_email=m.user.email if m.user else None,
            user_full_name=m.user.full_name if m.user else None,
            role=m.role,
            permissions=m.permissions,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in members
    ]


async def add_workspace_member(
    db: AsyncSession,
    *,
    workspace: Workspace,
    actor: User,
    payload: WorkspaceMemberAdd,
    ip_address: str | None = None,
) -> WorkspaceMemberResponse:
    if workspace.mode == WorkspaceMode.PERSONAL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Personal Mode workspaces do not support team members.",
        )

    target_user = await db.scalar(
        select(User).where(User.email == payload.email.lower().strip())
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target user not found. Ask them to register first.",
        )

    existing = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == target_user.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this workspace.",
        )

    if payload.role == WorkspaceRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot assign OWNER role when adding a member.",
        )

    member = WorkspaceMember(
        workspace_id=workspace.id,
        user_id=target_user.id,
        role=payload.role,
        permissions=payload.permissions,
        is_active=True,
    )
    db.add(member)
    await db.flush()

    await record_audit_log(
        db,
        action="workspace.member_added",
        resource_type="workspace_member",
        resource_id=str(member.id),
        workspace_id=workspace.id,
        user_id=actor.id,
        ip_address=ip_address,
        details={"member_user_id": str(target_user.id), "role": payload.role.value},
    )
    await db.commit()
    await db.refresh(member)

    return WorkspaceMemberResponse(
        id=member.id,
        workspace_id=member.workspace_id,
        user_id=member.user_id,
        user_email=target_user.email,
        user_full_name=target_user.full_name,
        role=member.role,
        permissions=member.permissions,
        is_active=member.is_active,
        created_at=member.created_at,
    )


async def update_workspace_member(
    db: AsyncSession,
    *,
    workspace: Workspace,
    member_id: UUID,
    actor: User,
    payload: WorkspaceMemberUpdate,
    ip_address: str | None = None,
) -> WorkspaceMemberResponse:
    member = await db.scalar(
        select(WorkspaceMember)
        .options(selectinload(WorkspaceMember.user))
        .where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == workspace.id,
        )
    )
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    if member.role == WorkspaceRole.OWNER and payload.role and payload.role != WorkspaceRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot downgrade the workspace owner.",
        )

    if payload.role is not None:
        if payload.role == WorkspaceRole.OWNER and member.role != WorkspaceRole.OWNER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot promote a member to owner via this endpoint.",
            )
        member.role = payload.role
    if payload.permissions is not None:
        member.permissions = payload.permissions
    if payload.is_active is not None:
        if member.role == WorkspaceRole.OWNER and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate the workspace owner.",
            )
        member.is_active = payload.is_active

    await record_audit_log(
        db,
        action="workspace.member_updated",
        resource_type="workspace_member",
        resource_id=str(member.id),
        workspace_id=workspace.id,
        user_id=actor.id,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(member)

    return WorkspaceMemberResponse(
        id=member.id,
        workspace_id=member.workspace_id,
        user_id=member.user_id,
        user_email=member.user.email if member.user else None,
        user_full_name=member.user.full_name if member.user else None,
        role=member.role,
        permissions=member.permissions,
        is_active=member.is_active,
        created_at=member.created_at,
    )


async def remove_workspace_member(
    db: AsyncSession,
    *,
    workspace: Workspace,
    member_id: UUID,
    actor: User,
    ip_address: str | None = None,
) -> None:
    member = await db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.id == member_id,
            WorkspaceMember.workspace_id == workspace.id,
        )
    )
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")
    if member.role == WorkspaceRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the workspace owner.",
        )

    await db.delete(member)
    await record_audit_log(
        db,
        action="workspace.member_removed",
        resource_type="workspace_member",
        resource_id=str(member_id),
        workspace_id=workspace.id,
        user_id=actor.id,
        ip_address=ip_address,
    )
    await db.commit()


async def list_workspace_audit_logs(
    db: AsyncSession, workspace_id: UUID, limit: int = 50
) -> list[AuditLog]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.workspace_id == workspace_id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 200))
    )
    return list((await db.scalars(stmt)).all())
