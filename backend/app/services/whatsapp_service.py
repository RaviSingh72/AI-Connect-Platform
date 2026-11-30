import hashlib
import hmac
from datetime import UTC, datetime
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gemini_client import GeminiNotConfiguredError, gemini_client
from app.ai.graph import run_shared_ai_agent
from app.core.config import get_settings
from app.core.security import CredentialCipher
from app.db.models.agent_settings import AgentSettings
from app.db.models.contact import Contact
from app.db.models.conversation import ChannelType, Conversation, ConversationStatus
from app.db.models.subscription import Subscription
from app.db.models.whatsapp import (
    MessageDirection,
    MessageStatus,
    MessageType,
    WhatsappAccount,
    WhatsappMessage,
)
from app.services.audit_service import record_audit_log
from app.services.realtime import event_broker

META_GRAPH_BASE = "https://graph.facebook.com/v21.0"


class WhatsappNotConfiguredError(RuntimeError):
    """Raised when Meta WhatsApp Business Cloud API credentials are missing."""


def verify_meta_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    if not app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    provided = signature_header.split("sha256=", 1)[1].strip()
    return hmac.compare_digest(expected, provided)


async def resolve_whatsapp_credentials(
    db: AsyncSession, workspace_id: UUID
) -> tuple[WhatsappAccount | None, str, str]:
    """Return (account_row_or_none, phone_number_id, plaintext_access_token)."""
    account = await db.scalar(
        select(WhatsappAccount).where(
            WhatsappAccount.workspace_id == workspace_id,
            WhatsappAccount.is_active.is_(True),
        )
    )
    if account is not None:
        cipher = CredentialCipher()
        return account, account.phone_number_id, cipher.decrypt(account.access_token_encrypted)

    settings = get_settings()
    if settings.WHATSAPP_ACCESS_TOKEN.strip() and settings.WHATSAPP_PHONE_NUMBER_ID.strip():
        return None, settings.WHATSAPP_PHONE_NUMBER_ID.strip(), settings.WHATSAPP_ACCESS_TOKEN.strip()

    raise WhatsappNotConfiguredError(
        "Official Meta WhatsApp Business Cloud API credentials are awaiting configuration."
    )


async def send_meta_cloud_message(
    *,
    phone_number_id: str,
    access_token: str,
    to_wa_id: str,
    message_type: MessageType,
    text: str | None = None,
    template_name: str | None = None,
    template_language: str = "en_US",
    template_components: list[dict] | None = None,
    media_url: str | None = None,
) -> dict:
    payload: dict = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_wa_id.lstrip("+"),
    }
    if message_type == MessageType.TEMPLATE:
        if not template_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="template_name is required for template messages.",
            )
        payload["type"] = "template"
        payload["template"] = {
            "name": template_name,
            "language": {"code": template_language},
            "components": template_components or [],
        }
    elif message_type == MessageType.AUDIO and media_url:
        payload["type"] = "audio"
        payload["audio"] = {"link": media_url}
    elif message_type == MessageType.IMAGE and media_url:
        payload["type"] = "image"
        payload["image"] = {"link": media_url, "caption": text or ""}
    elif message_type == MessageType.DOCUMENT and media_url:
        payload["type"] = "document"
        payload["document"] = {"link": media_url, "caption": text or ""}
    else:
        if not text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="text body is required for text messages.",
            )
        payload["type"] = "text"
        payload["text"] = {"preview_url": False, "body": text}

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{META_GRAPH_BASE}/{phone_number_id}/messages",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        data = resp.json()
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Meta Cloud API error ({resp.status_code}): {data}",
            )
        return data


async def _find_or_create_contact(
    db: AsyncSession, *, workspace_id: UUID, wa_id: str, profile_name: str | None
) -> Contact:
    normalized_phone = wa_id if wa_id.startswith("+") else f"+{wa_id}"
    contact = await db.scalar(
        select(Contact).where(
            Contact.workspace_id == workspace_id,
            Contact.phone_e164 == normalized_phone,
        )
    )
    if contact is None:
        contact = Contact(
            workspace_id=workspace_id,
            full_name=(profile_name or normalized_phone)[:140],
            phone_e164=normalized_phone,
            whatsapp_wa_id=wa_id.lstrip("+"),
            is_authorized=True,
            consent_whatsapp=True,
        )
        db.add(contact)
        await db.flush()
    return contact


async def _find_or_create_conversation(
    db: AsyncSession, *, workspace_id: UUID, contact_id: UUID
) -> Conversation:
    conv = await db.scalar(
        select(Conversation)
        .where(
            Conversation.workspace_id == workspace_id,
            Conversation.contact_id == contact_id,
            Conversation.channel.in_([ChannelType.WHATSAPP, ChannelType.UNIFIED]),
            Conversation.status != ConversationStatus.CLOSED,
        )
        .order_by(Conversation.updated_at.desc())
    )
    if conv is None:
        conv = Conversation(
            workspace_id=workspace_id,
            contact_id=contact_id,
            channel=ChannelType.WHATSAPP,
            status=ConversationStatus.ACTIVE,
            language="hinglish",
        )
        db.add(conv)
        await db.flush()
    return conv


async def process_meta_webhook_payload(db: AsyncSession, payload: dict) -> dict:
    """Process official Meta WhatsApp Business Cloud API webhook events idempotently."""
    processed_messages = 0
    duplicate_skipped = 0
    status_updates = 0

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            metadata = value.get("metadata", {})
            phone_number_id = metadata.get("phone_number_id")
            if not phone_number_id:
                continue

            account = await db.scalar(
                select(WhatsappAccount).where(
                    WhatsappAccount.phone_number_id == phone_number_id,
                    WhatsappAccount.is_active.is_(True),
                )
            )
            if account is None:
                continue

            # 1. Handle delivery/read status updates
            for st in value.get("statuses", []):
                msg_id = st.get("id")
                st_str = st.get("status", "").lower()
                if msg_id and st_str in {s.value for s in MessageStatus}:
                    existing_msg = await db.scalar(
                        select(WhatsappMessage).where(
                            WhatsappMessage.provider_message_id == msg_id
                        )
                    )
                    if existing_msg:
                        existing_msg.status = MessageStatus(st_str)
                        status_updates += 1

            # 2. Handle inbound messages with duplicate prevention
            contacts_meta = {
                c.get("wa_id"): c.get("profile", {}).get("name")
                for c in value.get("contacts", [])
                if c.get("wa_id")
            }

            for msg in value.get("messages", []):
                provider_msg_id = msg.get("id")
                if not provider_msg_id:
                    continue

                duplicate = await db.scalar(
                    select(WhatsappMessage.id).where(
                        WhatsappMessage.provider_message_id == provider_msg_id
                    )
                )
                if duplicate is not None:
                    duplicate_skipped += 1
                    continue

                from_wa = msg.get("from", "")
                msg_type_raw = msg.get("type", "text")
                contact = await _find_or_create_contact(
                    db,
                    workspace_id=account.workspace_id,
                    wa_id=from_wa,
                    profile_name=contacts_meta.get(from_wa),
                )
                conv = await _find_or_create_conversation(
                    db, workspace_id=account.workspace_id, contact_id=contact.id
                )
                conv.last_message_at = datetime.now(UTC)

                body_text = None
                media_url = None
                media_mime = None
                mapped_type = MessageType.TEXT

                if msg_type_raw == "text":
                    body_text = msg.get("text", {}).get("body", "")
                    mapped_type = MessageType.TEXT
                elif msg_type_raw == "audio":
                    mapped_type = MessageType.AUDIO
                    media_mime = msg.get("audio", {}).get("mime_type")
                    media_url = msg.get("audio", {}).get("id")
                    body_text = msg.get("audio", {}).get("transcript") or "[Voice message received]"
                elif msg_type_raw == "image":
                    mapped_type = MessageType.IMAGE
                    media_mime = msg.get("image", {}).get("mime_type")
                    media_url = msg.get("image", {}).get("id")
                    body_text = msg.get("image", {}).get("caption") or "[Image received]"
                elif msg_type_raw == "document":
                    mapped_type = MessageType.DOCUMENT
                    media_mime = msg.get("document", {}).get("mime_type")
                    media_url = msg.get("document", {}).get("id")
                    body_text = (
                        msg.get("document", {}).get("caption")
                        or msg.get("document", {}).get("filename")
                        or "[Document received]"
                    )

                inbound = WhatsappMessage(
                    workspace_id=account.workspace_id,
                    whatsapp_account_id=account.id,
                    conversation_id=conv.id,
                    contact_id=contact.id,
                    provider_message_id=provider_msg_id,
                    direction=MessageDirection.INBOUND,
                    message_type=mapped_type,
                    body=body_text,
                    media_url=media_url,
                    media_mime_type=media_mime,
                    status=MessageStatus.RECEIVED,
                    raw_payload=msg,
                )
                db.add(inbound)
                await db.flush()
                processed_messages += 1

                # Update subscription counter
                sub = await db.scalar(
                    select(Subscription).where(Subscription.workspace_id == account.workspace_id)
                )
                if sub:
                    sub.monthly_whatsapp_messages_used += 1

                await event_broker.broadcast(
                    account.workspace_id,
                    "whatsapp_message_received",
                    {
                        "conversation_id": str(conv.id),
                        "contact_id": str(contact.id),
                        "message_type": mapped_type.value,
                        "body": body_text,
                    },
                )

                # Check settings & human takeover before AI auto-reply
                agent_cfg = await db.scalar(
                    select(AgentSettings).where(AgentSettings.workspace_id == account.workspace_id)
                )
                auto_reply_enabled = agent_cfg.auto_reply_whatsapp if agent_cfg else True

                if (
                    auto_reply_enabled
                    and conv.status == ConversationStatus.ACTIVE
                    and contact.is_authorized
                    and contact.consent_whatsapp
                    and body_text
                ):
                    ai_result = await run_shared_ai_agent(
                        db,
                        workspace_id=account.workspace_id,
                        channel="whatsapp",
                        user_message=body_text,
                        contact_id=contact.id,
                        conversation_id=conv.id,
                        caller_phone=contact.phone_e164,
                    )
                    reply_text = ai_result.get("reply_text")
                    if reply_text and ai_result.get("status") in {"ok", "escalated"}:
                        cipher = CredentialCipher()
                        access_token = cipher.decrypt(account.access_token_encrypted)
                        outbound_status = MessageStatus.QUEUED
                        provider_out_id = None
                        err_msg = None
                        try:
                            meta_res = await send_meta_cloud_message(
                                phone_number_id=account.phone_number_id,
                                access_token=access_token,
                                to_wa_id=from_wa,
                                message_type=MessageType.TEXT,
                                text=reply_text,
                            )
                            msgs_out = meta_res.get("messages", [])
                            provider_out_id = msgs_out[0].get("id") if msgs_out else None
                            outbound_status = MessageStatus.SENT
                        except Exception as exc:
                            outbound_status = MessageStatus.FAILED
                            err_msg = str(exc)

                        outbound = WhatsappMessage(
                            workspace_id=account.workspace_id,
                            whatsapp_account_id=account.id,
                            conversation_id=conv.id,
                            contact_id=contact.id,
                            provider_message_id=provider_out_id,
                            direction=MessageDirection.OUTBOUND,
                            message_type=MessageType.TEXT,
                            body=reply_text,
                            status=outbound_status,
                            error_message=err_msg,
                            raw_payload={"source": "ai_auto_reply"},
                        )
                        db.add(outbound)

    await db.commit()
    return {
        "processed_messages": processed_messages,
        "duplicate_skipped": duplicate_skipped,
        "status_updates": status_updates,
    }


async def analyze_whatsapp_media_bytes(data: bytes, mime_type: str, prompt: str) -> str:
    """Transcribe WhatsApp voice notes or understand images/documents via Gemini."""
    try:
        return await gemini_client.analyze_media(prompt=prompt, data=data, mime_type=mime_type)
    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GEMINI_API_KEY is not configured for multimodal media understanding.",
        ) from exc


async def toggle_human_takeover(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    conversation_id: UUID,
    actor_user_id: UUID,
    takeover: bool,
) -> Conversation:
    conv = await db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    conv.status = ConversationStatus.HUMAN_TAKEOVER if takeover else ConversationStatus.ACTIVE
    await record_audit_log(
        db,
        action="whatsapp.human_takeover" if takeover else "whatsapp.ai_resumed",
        resource_type="conversation",
        resource_id=str(conv.id),
        workspace_id=workspace_id,
        user_id=actor_user_id,
    )
    await db.commit()
    await db.refresh(conv)
    await event_broker.broadcast(
        workspace_id,
        "conversation_status_changed",
        {"conversation_id": str(conv.id), "status": conv.status.value},
    )
    return conv
