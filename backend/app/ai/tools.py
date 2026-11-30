from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.contact import Contact
from app.db.models.conversation import Conversation, ConversationStatus
from app.db.models.knowledge import AgentMemory, MemoryType
from app.services.audit_service import record_audit_log
from app.services.realtime import event_broker


async def lookup_authorized_contact(
    db: AsyncSession, *, workspace_id: UUID, phone_e164: str | None = None, wa_id: str | None = None
) -> Contact | None:
    if phone_e164:
        contact = await db.scalar(
            select(Contact).where(
                Contact.workspace_id == workspace_id,
                Contact.phone_e164 == phone_e164.strip(),
            )
        )
        if contact:
            return contact
    if wa_id:
        return await db.scalar(
            select(Contact).where(
                Contact.workspace_id == workspace_id,
                Contact.whatsapp_wa_id == wa_id.strip(),
            )
        )
    return None


async def save_memory_fact(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    contact_id: UUID | None,
    conversation_id: UUID | None,
    channel_source: str,
    memory_type: MemoryType,
    content: str,
    importance: float = 0.75,
) -> AgentMemory:
    mem = AgentMemory(
        workspace_id=workspace_id,
        contact_id=contact_id,
        conversation_id=conversation_id,
        channel_source=channel_source,
        memory_type=memory_type,
        content=content,
        importance=importance,
    )
    db.add(mem)
    await db.flush()
    return mem


async def book_appointment(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    contact_id: UUID | None,
    conversation_id: UUID | None,
    channel_source: str,
    requested_slot: str,
    purpose: str,
) -> dict:
    mem = await save_memory_fact(
        db,
        workspace_id=workspace_id,
        contact_id=contact_id,
        conversation_id=conversation_id,
        channel_source=channel_source,
        memory_type=MemoryType.APPOINTMENT,
        content=f"Appointment requested: {purpose} | Slot: {requested_slot}",
        importance=0.9,
    )
    await record_audit_log(
        db,
        action="ai.appointment_booked",
        resource_type="agent_memory",
        resource_id=str(mem.id),
        workspace_id=workspace_id,
        details={"slot": requested_slot, "purpose": purpose, "channel": channel_source},
    )
    return {"status": "booked", "memory_id": str(mem.id), "slot": requested_slot, "purpose": purpose}


async def capture_lead(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    contact_id: UUID | None,
    conversation_id: UUID | None,
    channel_source: str,
    summary: str,
) -> dict:
    mem = await save_memory_fact(
        db,
        workspace_id=workspace_id,
        contact_id=contact_id,
        conversation_id=conversation_id,
        channel_source=channel_source,
        memory_type=MemoryType.LEAD,
        content=f"Lead captured ({channel_source}): {summary}",
        importance=0.85,
    )
    if contact_id:
        contact = await db.scalar(
            select(Contact).where(Contact.id == contact_id, Contact.workspace_id == workspace_id)
        )
        if contact and "lead" not in contact.tags:
            contact.tags = [*contact.tags, "lead"]
    return {"status": "captured", "memory_id": str(mem.id)}


async def request_human_handover(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    conversation_id: UUID | None,
    reason: str,
) -> dict:
    if conversation_id:
        conv = await db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.workspace_id == workspace_id,
            )
        )
        if conv:
            conv.status = ConversationStatus.HUMAN_TAKEOVER
            await db.flush()
    await record_audit_log(
        db,
        action="ai.human_handover_requested",
        resource_type="conversation",
        resource_id=str(conversation_id) if conversation_id else None,
        workspace_id=workspace_id,
        details={"reason": reason},
    )
    await event_broker.broadcast(
        workspace_id,
        "human_handover",
        {"conversation_id": str(conversation_id) if conversation_id else None, "reason": reason},
    )
    return {"status": "escalated", "reason": reason}
