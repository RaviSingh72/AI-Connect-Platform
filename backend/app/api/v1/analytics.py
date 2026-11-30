from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context
from app.db.models.call import Call
from app.db.models.contact import Contact
from app.db.models.conversation import Conversation, ConversationStatus
from app.db.models.knowledge import AgentMemory, KnowledgeDocument
from app.db.models.whatsapp import WhatsappMessage
from app.db.session import get_db

router = APIRouter(prefix="/workspaces/{workspace_id}/analytics", tags=["Analytics"])


@router.get("/overview")
async def get_workspace_overview(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> dict:
    wid = ctx.workspace.id
    total_contacts = await db.scalar(
        select(func.count(Contact.id)).where(Contact.workspace_id == wid)
    )
    total_calls = await db.scalar(select(func.count(Call.id)).where(Call.workspace_id == wid))
    total_call_seconds = await db.scalar(
        select(func.coalesce(func.sum(Call.duration_seconds), 0)).where(Call.workspace_id == wid)
    )
    total_whatsapp_messages = await db.scalar(
        select(func.count(WhatsappMessage.id)).where(WhatsappMessage.workspace_id == wid)
    )
    active_takeovers = await db.scalar(
        select(func.count(Conversation.id)).where(
            Conversation.workspace_id == wid,
            Conversation.status == ConversationStatus.HUMAN_TAKEOVER,
        )
    )
    memory_count = await db.scalar(
        select(func.count(AgentMemory.id)).where(AgentMemory.workspace_id == wid)
    )
    knowledge_chunks = await db.scalar(
        select(func.count(KnowledgeDocument.id)).where(KnowledgeDocument.workspace_id == wid)
    )

    return {
        "workspace_id": str(wid),
        "mode": ctx.workspace.mode.value,
        "contacts": total_contacts or 0,
        "calls": total_calls or 0,
        "call_duration_seconds": int(total_call_seconds or 0),
        "whatsapp_messages": total_whatsapp_messages or 0,
        "human_takeovers_active": active_takeovers or 0,
        "memory_items": memory_count or 0,
        "knowledge_chunks": knowledge_chunks or 0,
    }
