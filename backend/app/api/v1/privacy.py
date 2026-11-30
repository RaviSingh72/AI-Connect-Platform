from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_roles
from app.db.models.call import Call, CallTranscript
from app.db.models.contact import Contact
from app.db.models.conversation import Conversation
from app.db.models.knowledge import AgentMemory
from app.db.models.whatsapp import WhatsappMessage
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/workspaces/{workspace_id}/privacy", tags=["Privacy & Data Deletion"])


@router.get("/contacts/{contact_id}/export")
async def export_contact_data(
    contact_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    contact = await db.scalar(
        select(Contact).where(Contact.id == contact_id, Contact.workspace_id == ctx.workspace.id)
    )
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")

    calls = (
        await db.scalars(
            select(Call).where(Call.workspace_id == ctx.workspace.id, Call.contact_id == contact_id)
        )
    ).all()
    messages = (
        await db.scalars(
            select(WhatsappMessage).where(
                WhatsappMessage.workspace_id == ctx.workspace.id,
                WhatsappMessage.contact_id == contact_id,
            )
        )
    ).all()
    memories = (
        await db.scalars(
            select(AgentMemory).where(
                AgentMemory.workspace_id == ctx.workspace.id,
                AgentMemory.contact_id == contact_id,
            )
        )
    ).all()

    return {
        "contact": {
            "id": str(contact.id),
            "full_name": contact.full_name,
            "phone_e164": contact.phone_e164,
            "email": contact.email,
            "consents": {
                "voice": contact.consent_voice,
                "whatsapp": contact.consent_whatsapp,
                "recording": contact.consent_recording,
            },
        },
        "calls_count": len(calls),
        "whatsapp_messages_count": len(messages),
        "memories": [m.content for m in memories],
    }


@router.delete("/contacts/{contact_id}/erase")
async def erase_contact_data(
    contact_id: UUID,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    contact = await db.scalar(
        select(Contact).where(Contact.id == contact_id, Contact.workspace_id == ctx.workspace.id)
    )
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")

    call_ids = list(
        (
            await db.scalars(
                select(Call.id).where(
                    Call.workspace_id == ctx.workspace.id, Call.contact_id == contact_id
                )
            )
        ).all()
    )
    if call_ids:
        await db.execute(delete(CallTranscript).where(CallTranscript.call_id.in_(call_ids)))
        await db.execute(delete(Call).where(Call.id.in_(call_ids)))

    await db.execute(
        delete(WhatsappMessage).where(
            WhatsappMessage.workspace_id == ctx.workspace.id,
            WhatsappMessage.contact_id == contact_id,
        )
    )
    await db.execute(
        delete(AgentMemory).where(
            AgentMemory.workspace_id == ctx.workspace.id,
            AgentMemory.contact_id == contact_id,
        )
    )
    await db.execute(
        delete(Conversation).where(
            Conversation.workspace_id == ctx.workspace.id,
            Conversation.contact_id == contact_id,
        )
    )
    await db.delete(contact)

    await record_audit_log(
        db,
        action="privacy.contact_erased",
        resource_type="contact",
        resource_id=str(contact_id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return {"status": "erased", "contact_id": str(contact_id)}
