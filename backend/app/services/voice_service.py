import base64
import hashlib
import hmac
from datetime import UTC, datetime
from uuid import UUID
from xml.sax.saxutils import escape

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gemini_client import GeminiNotConfiguredError, gemini_client
from app.ai.graph import run_shared_ai_agent
from app.core.config import get_settings
from app.db.models.agent_settings import AgentSettings
from app.db.models.call import Call, CallDirection, CallStatus, CallTranscript, TranscriptSpeaker
from app.db.models.contact import Contact
from app.db.models.conversation import ChannelType, Conversation, ConversationStatus
from app.db.models.subscription import Subscription
from app.services.audit_service import record_audit_log
from app.services.realtime import event_broker


class VoiceProviderNotConfiguredError(RuntimeError):
    """Raised when Twilio/Exotel credentials are missing from environment."""


def verify_twilio_signature(url: str, params: dict[str, str], signature: str | None, auth_token: str) -> bool:
    if not auth_token:
        return True
    if not signature:
        return False
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params.keys()))
    digest = hmac.new(auth_token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(expected, signature)


def build_stream_ws_url(call_id: UUID) -> str:
    base = get_settings().PUBLIC_BASE_URL.rstrip("/")
    ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
    return f"{ws_base}{get_settings().API_V1_PREFIX}/voice/stream/{call_id}"


def build_twilio_twiml(*, call_id: UUID, ai_disclosure: str, recording_disclosure: str) -> str:
    ws_url = escape(build_stream_ws_url(call_id))
    disclosure_xml = escape(f"{ai_disclosure} {recording_disclosure}")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Say language="en-IN">{disclosure_xml}</Say>'
        "<Connect>"
        f'<Stream url="{ws_url}" />'
        "</Connect>"
        "</Response>"
    )


async def initiate_outbound_provider_call(
    *,
    to_number: str,
    call_id: UUID,
    ai_disclosure: str,
    recording_disclosure: str,
) -> dict:
    settings = get_settings()
    twiml = build_twilio_twiml(
        call_id=call_id,
        ai_disclosure=ai_disclosure,
        recording_disclosure=recording_disclosure,
    )

    if settings.VOICE_PROVIDER == "twilio":
        sid = settings.TWILIO_ACCOUNT_SID.strip()
        token = settings.TWILIO_AUTH_TOKEN.strip()
        from_num = settings.TWILIO_PHONE_NUMBER.strip()
        if not (sid and token and from_num):
            raise VoiceProviderNotConfiguredError(
                "Twilio credentials (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER) are awaiting configuration."
            )
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json",
                auth=(sid, token),
                data={"To": to_number, "From": from_num, "Twiml": twiml},
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Twilio API error ({resp.status_code}): {resp.text}",
                )
            return resp.json()

    exotel_sid = settings.EXOTEL_SID.strip()
    exotel_key = settings.EXOTEL_API_KEY.strip()
    exotel_token = settings.EXOTEL_API_TOKEN.strip()
    caller_id = settings.EXOTEL_CALLER_ID.strip()
    if not (exotel_sid and exotel_key and exotel_token and caller_id):
        raise VoiceProviderNotConfiguredError(
            "Exotel credentials (EXOTEL_SID, EXOTEL_API_KEY, EXOTEL_API_TOKEN, EXOTEL_CALLER_ID) are awaiting configuration."
        )
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"https://api.exotel.com/v1/Accounts/{exotel_sid}/Calls/connect.json",
            auth=(exotel_key, exotel_token),
            data={"From": caller_id, "To": to_number, "CallerId": caller_id},
        )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Exotel API error ({resp.status_code}): {resp.text}",
            )
        return resp.json()


async def register_inbound_call(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    provider: str,
    provider_call_sid: str | None,
    from_number: str,
    to_number: str,
) -> tuple[Call, AgentSettings | None]:
    contact = await db.scalar(
        select(Contact).where(
            Contact.workspace_id == workspace_id,
            Contact.phone_e164 == from_number.strip(),
        )
    )
    settings_row = await db.scalar(
        select(AgentSettings).where(AgentSettings.workspace_id == workspace_id)
    )

    conv = None
    if contact:
        conv = await db.scalar(
            select(Conversation)
            .where(
                Conversation.workspace_id == workspace_id,
                Conversation.contact_id == contact.id,
                Conversation.status != ConversationStatus.CLOSED,
            )
            .order_by(Conversation.updated_at.desc())
        )
    if conv is None:
        conv = Conversation(
            workspace_id=workspace_id,
            contact_id=contact.id if contact else None,
            channel=ChannelType.VOICE,
            status=ConversationStatus.ACTIVE,
            language=contact.language_pref if contact else (settings_row.default_language if settings_row else "hinglish"),
        )
        db.add(conv)
        await db.flush()

    call = Call(
        workspace_id=workspace_id,
        contact_id=contact.id if contact else None,
        conversation_id=conv.id,
        provider=provider,
        provider_call_sid=provider_call_sid,
        direction=CallDirection.INBOUND,
        from_number=from_number.strip(),
        to_number=to_number.strip(),
        status=CallStatus.RINGING,
        language=conv.language,
        ai_disclosed=True,
        recording_consent_granted=contact.consent_recording if contact else False,
        started_at=datetime.now(UTC),
        metadata_json={"caller_identified": contact is not None, "caller_name": contact.full_name if contact else None},
    )
    db.add(call)
    await db.flush()

    disclosure_line = (
        settings_row.ai_disclosure_text
        if settings_row
        else "Hello, I am AI Connect, an AI assistant. I am not a human representative."
    )
    db.add(
        CallTranscript(
            call_id=call.id,
            workspace_id=workspace_id,
            speaker=TranscriptSpeaker.AI,
            text=disclosure_line,
            language=call.language,
            sequence_index=0,
        )
    )
    await db.commit()
    await db.refresh(call)

    await event_broker.broadcast(
        workspace_id,
        "call_started",
        {
            "call_id": str(call.id),
            "from_number": call.from_number,
            "direction": call.direction.value,
            "caller_name": contact.full_name if contact else "Unknown Caller",
        },
    )
    return call, settings_row


async def append_transcript_and_respond(
    db: AsyncSession,
    *,
    call: Call,
    caller_text: str,
) -> dict:
    max_seq = await db.scalar(
        select(func.coalesce(func.max(CallTranscript.sequence_index), 0)).where(
            CallTranscript.call_id == call.id
        )
    )
    next_seq = int(max_seq or 0) + 1

    db.add(
        CallTranscript(
            call_id=call.id,
            workspace_id=call.workspace_id,
            speaker=TranscriptSpeaker.CALLER,
            text=caller_text,
            language=call.language,
            sequence_index=next_seq,
        )
    )
    await db.flush()

    ai_result = await run_shared_ai_agent(
        db,
        workspace_id=call.workspace_id,
        channel="voice",
        user_message=caller_text,
        contact_id=call.contact_id,
        conversation_id=call.conversation_id,
        caller_phone=call.from_number,
        language=call.language,
    )

    reply_text = ai_result.get("reply_text")
    if ai_result.get("status") == "awaiting_configuration":
        return {
            "status": "awaiting_configuration",
            "reply_text": None,
            "escalated": False,
        }

    if ai_result.get("status") == "blocked":
        reply_text = ai_result.get("block_reason") or "Permission required before continuing."

    if reply_text:
        db.add(
            CallTranscript(
                call_id=call.id,
                workspace_id=call.workspace_id,
                speaker=TranscriptSpeaker.AI,
                text=reply_text,
                language=ai_result.get("language", call.language),
                sequence_index=next_seq + 1,
            )
        )
    if ai_result.get("human_escalated"):
        call.transferred_to_human = True
        call.status = CallStatus.TRANSFERRED

    await db.commit()
    return {
        "status": ai_result.get("status", "ok"),
        "reply_text": reply_text,
        "language": ai_result.get("language", call.language),
        "escalated": bool(ai_result.get("human_escalated")),
    }


async def finalize_call_summary(db: AsyncSession, *, call: Call, duration_seconds: int = 0) -> Call:
    call.ended_at = datetime.now(UTC)
    if call.status not in {CallStatus.TRANSFERRED, CallStatus.FAILED}:
        call.status = CallStatus.COMPLETED
    if duration_seconds > 0:
        call.duration_seconds = duration_seconds
    elif call.started_at:
        start_dt = call.started_at if call.started_at.tzinfo else call.started_at.replace(tzinfo=UTC)
        call.duration_seconds = max(int((call.ended_at - start_dt).total_seconds()), 1)

    transcripts = (
        await db.scalars(
            select(CallTranscript)
            .where(CallTranscript.call_id == call.id)
            .order_by(CallTranscript.sequence_index.asc())
        )
    ).all()

    transcript_lines = [f"{t.speaker.value}: {t.text}" for t in transcripts]
    if gemini_client.is_configured() and transcript_lines:
        try:
            call.summary = await gemini_client.generate_text(
                system_prompt="Summarize this phone call in 2-3 concise bullet points.",
                user_prompt="\n".join(transcript_lines),
            )
        except GeminiNotConfiguredError:
            call.summary = " | ".join(transcript_lines[:4])[:400]
    else:
        call.summary = " | ".join(transcript_lines[:4])[:400] if transcript_lines else "No transcript captured."

    sub = await db.scalar(
        select(Subscription).where(Subscription.workspace_id == call.workspace_id)
    )
    if sub and call.duration_seconds > 0:
        sub.monthly_voice_minutes_used += max(1, (call.duration_seconds + 59) // 60)

    await db.commit()
    await db.refresh(call)
    await event_broker.broadcast(
        call.workspace_id,
        "call_completed",
        {"call_id": str(call.id), "status": call.status.value, "summary": call.summary},
    )
    return call


async def transcribe_audio_chunk(audio_b64: str, mime_type: str = "audio/wav") -> str | None:
    if not gemini_client.is_configured():
        return None
    raw = base64.b64decode(audio_b64)
    return await gemini_client.analyze_media(
        prompt="Transcribe this spoken audio accurately in its original language (English, Hindi, Hinglish, or Bhojpuri). Output only the transcript text.",
        data=raw,
        mime_type=mime_type,
    )


async def transfer_call_to_human(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    call_id: UUID,
    actor_user_id: UUID,
    target_phone: str | None = None,
) -> Call:
    call = await db.scalar(
        select(Call).where(Call.id == call_id, Call.workspace_id == workspace_id)
    )
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")

    call.transferred_to_human = True
    call.status = CallStatus.TRANSFERRED
    if target_phone:
        call.metadata_json = {**call.metadata_json, "transfer_target": target_phone}

    # If live Twilio call SID and credentials are available, redirect the active call
    settings = get_settings()
    if (
        settings.VOICE_PROVIDER == "twilio"
        and call.provider_call_sid
        and target_phone
        and settings.TWILIO_ACCOUNT_SID.strip()
        and settings.TWILIO_AUTH_TOKEN.strip()
    ):
        sid = settings.TWILIO_ACCOUNT_SID.strip()
        tok = settings.TWILIO_AUTH_TOKEN.strip()
        dial_twiml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Dial>{escape(target_phone)}</Dial></Response>'
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls/{call.provider_call_sid}.json",
                auth=(sid, tok),
                data={"Twiml": dial_twiml},
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Twilio transfer failed ({resp.status_code}): {resp.text}",
                )

    await record_audit_log(
        db,
        action="voice.human_transfer",
        resource_type="call",
        resource_id=str(call.id),
        workspace_id=workspace_id,
        user_id=actor_user_id,
        details={"target_phone": target_phone},
    )
    await db.commit()
    await db.refresh(call)
    await event_broker.broadcast(
        workspace_id,
        "call_transferred",
        {"call_id": str(call.id), "target_phone": target_phone},
    )
    return call
