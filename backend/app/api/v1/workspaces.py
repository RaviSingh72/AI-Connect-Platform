from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_current_user,
    get_workspace_context,
    require_workspace_roles,
)
from app.db.models.user import User
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.schemas.workspace import (
    AuditLogResponse,
    WorkspaceCreate,
    WorkspaceMemberAdd,
    WorkspaceMemberResponse,
    WorkspaceMemberUpdate,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from app.services.workspace_service import (
    add_workspace_member,
    create_workspace,
    list_user_workspaces,
    list_workspace_audit_logs,
    list_workspace_members,
    remove_workspace_member,
    update_workspace,
    update_workspace_member,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces & RBAC"])


@router.get("", response_model=list[WorkspaceResponse])
async def get_my_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    return await list_user_workspaces(db, current_user.id)


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_new_workspace(
    payload: WorkspaceCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    ip = request.client.host if request.client else None
    return await create_workspace(db, owner=current_user, payload=payload, ip_address=ip)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace_detail(
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> WorkspaceResponse:
    resp = WorkspaceResponse.model_validate(ctx.workspace)
    resp.role = ctx.membership.role
    return resp


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def patch_workspace(
    payload: WorkspaceUpdate,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    ip = request.client.host if request.client else None
    resp = await update_workspace(
        db, workspace=ctx.workspace, actor=ctx.user, payload=payload, ip_address=ip
    )
    resp.role = ctx.membership.role
    return resp


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberResponse])
async def get_members(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceMemberResponse]:
    return await list_workspace_members(db, ctx.workspace.id)


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    payload: WorkspaceMemberAdd,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMemberResponse:
    ip = request.client.host if request.client else None
    return await add_workspace_member(
        db, workspace=ctx.workspace, actor=ctx.user, payload=payload, ip_address=ip
    )


@router.patch("/{workspace_id}/members/{member_id}", response_model=WorkspaceMemberResponse)
async def patch_member(
    member_id: UUID,
    payload: WorkspaceMemberUpdate,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMemberResponse:
    ip = request.client.host if request.client else None
    return await update_workspace_member(
        db,
        workspace=ctx.workspace,
        member_id=member_id,
        actor=ctx.user,
        payload=payload,
        ip_address=ip,
    )


@router.delete(
    "/{workspace_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_member(
    member_id: UUID,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> None:
    ip = request.client.host if request.client else None
    await remove_workspace_member(
        db, workspace=ctx.workspace, member_id=member_id, actor=ctx.user, ip_address=ip
    )


@router.get("/{workspace_id}/audit-logs", response_model=list[AuditLogResponse])
async def get_audit_logs(
    limit: int = 50,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    logs = await list_workspace_audit_logs(db, ctx.workspace.id, limit=limit)
    return [AuditLogResponse.model_validate(item) for item in logs]
