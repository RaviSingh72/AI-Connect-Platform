from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context
from app.db.models.call import Call, CallTranscript
from app.db.session import get_db
from app.schemas.calls import CallResponse, CallTranscriptResponse

router = APIRouter(prefix="/workspaces/{workspace_id}/calls", tags=["Call History"])


@router.get("", response_model=list[CallResponse])
async def list_calls(
    limit: int = 50,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[CallResponse]:
    stmt = (
        select(Call)
        .where(Call.workspace_id == ctx.workspace.id)
        .order_by(Call.created_at.desc())
        .limit(min(limit, 200))
    )
    rows = (await db.scalars(stmt)).all()
    return [CallResponse.model_validate(r) for r in rows]


@router.get("/{call_id}", response_model=CallResponse)
async def get_call(
    call_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> CallResponse:
    call = await db.scalar(
        select(Call).where(Call.id == call_id, Call.workspace_id == ctx.workspace.id)
    )
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")
    return CallResponse.model_validate(call)


@router.get("/{call_id}/transcript", response_model=list[CallTranscriptResponse])
async def get_call_transcript(
    call_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[CallTranscriptResponse]:
    call = await db.scalar(
        select(Call).where(Call.id == call_id, Call.workspace_id == ctx.workspace.id)
    )
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    stmt = (
        select(CallTranscript)
        .where(CallTranscript.call_id == call_id, CallTranscript.workspace_id == ctx.workspace.id)
        .order_by(CallTranscript.sequence_index.asc())
    )
    entries = (await db.scalars(stmt)).all()
    return [CallTranscriptResponse.model_validate(e) for e in entries]
