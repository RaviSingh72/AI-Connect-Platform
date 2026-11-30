from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_roles
from app.db.models.agent_settings import AgentSettings
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.schemas.settings import AgentSettingsResponse, AgentSettingsUpdate
from app.services.audit_service import record_audit_log
from app.services.workspace_defaults import provision_workspace_defaults

router = APIRouter(prefix="/workspaces/{workspace_id}/settings", tags=["AI & Security Settings"])


async def _get_or_create_settings(
    db: AsyncSession, ctx: WorkspaceContext
) -> AgentSettings:
    settings_row = await db.scalar(
        select(AgentSettings).where(AgentSettings.workspace_id == ctx.workspace.id)
    )
    if settings_row is None:
        await provision_workspace_defaults(
            db,
            workspace_id=ctx.workspace.id,
            workspace_name=ctx.workspace.name,
            mode=ctx.workspace.mode,
        )
        await db.commit()
        settings_row = await db.scalar(
            select(AgentSettings).where(AgentSettings.workspace_id == ctx.workspace.id)
        )
    assert settings_row is not None
    return settings_row


@router.get("", response_model=AgentSettingsResponse)
async def get_settings(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> AgentSettingsResponse:
    row = await _get_or_create_settings(db, ctx)
    return AgentSettingsResponse.model_validate(row)


@router.patch("", response_model=AgentSettingsResponse)
async def update_settings(
    payload: AgentSettingsUpdate,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AgentSettingsResponse:
    row = await _get_or_create_settings(db, ctx)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)

    await record_audit_log(
        db,
        action="settings.updated",
        resource_type="agent_settings",
        resource_id=str(row.id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(row)
    return AgentSettingsResponse.model_validate(row)
