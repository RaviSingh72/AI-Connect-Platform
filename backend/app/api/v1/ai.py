from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gemini_client import gemini_client
from app.ai.graph import run_shared_ai_agent
from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_roles
from app.core.config import get_settings
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db

router = APIRouter(prefix="/workspaces/{workspace_id}/ai", tags=["Shared AI Brain"])


class AIRespondRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    channel: str = Field(default="whatsapp", pattern="^(voice|whatsapp)$")
    contact_id: UUID | None = None
    conversation_id: UUID | None = None
    caller_phone: str | None = None
    language: str | None = Field(default=None, pattern="^(en|hi|hinglish|bhojpuri)$")


@router.get("/status")
async def get_ai_status(
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> dict:
    settings = get_settings()
    return {
        "workspace_id": str(ctx.workspace.id),
        "mode": ctx.workspace.mode.value,
        "provider": "gemini",
        "model": settings.GEMINI_MODEL,
        "orchestrator": "langgraph",
        "status": "configured" if gemini_client.is_configured() else "awaiting_configuration",
    }


@router.post("/respond")
async def invoke_ai_agent(
    payload: AIRespondRequest,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await run_shared_ai_agent(
        db,
        workspace_id=ctx.workspace.id,
        channel=payload.channel,
        user_message=payload.message,
        contact_id=payload.contact_id,
        conversation_id=payload.conversation_id,
        caller_phone=payload.caller_phone,
        language=payload.language,
    )
    if result.get("status") == "awaiting_configuration":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "awaiting_configuration",
                "message": "GEMINI_API_KEY is missing. Configure it in .env to enable AI responses.",
                "detected_intent": result.get("intent"),
                "detected_language": result.get("language"),
                "tool_events": result.get("tool_events", []),
            },
        )
    return dict(result)
