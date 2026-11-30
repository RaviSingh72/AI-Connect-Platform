import base64
from datetime import UTC, datetime
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_roles
from app.core.config import get_settings
from app.db.models.agent_settings import AgentSettings
from app.db.models.call import Call, CallDirection, CallStatus
from app.db.models.contact import Contact
from app.db.models.workspace import Workspace, WorkspaceRole
from app.db.session import get_db, get_session_factory
from app.schemas.calls import CallResponse
from app.services.audit_service import record_audit_log
from app.services.voice_service import (
    VoiceProviderNotConfiguredError,
    append_transcript_and_respond,
    build_twilio_twiml,
    finalize_call_summary,
    initiate_outbound_provider_call,
    register_inbound_call,
    transcribe_audio_chunk,
    transfer_call_to_human,
    verify_twilio_signature,
)

router = APIRouter(tags=["AI Voice Calling"])


class OutboundCallRequest(BaseModel):
    to_number: str = Field(min_length=6, max_length=32)
    contact_id: UUID | None = None
    language: str = Field(default="hinglish", pattern="^(en|hi|hinglish|bhojpuri)$")


class CallTransferRequest(BaseModel):
    target_phone: str | None = Field(default=None, max_length=32)


class CallConsentRequest(BaseModel):
    recording_consent_granted: bool


@router.post("/voice/twilio/inbound")
async def twilio_inbound_webhook(
    request: Request,
    workspace_id: UUID = Query(...),
    CallSid: str = Form(default=""),
    From: str = Form(...),
    To: str = Form(...),
    db: AsyncSession = Depends(get_db),
) -> Response:
    settings = get_settings()
    if settings.TWILIO_AUTH_TOKEN.strip():
        form_data = dict(await request.form())
        sig = request.headers.get("X-Twilio-Signature")
        if not verify_twilio_signature(
            str(request.url),
            {k: str(v) for k, v in form_data.items()},
            sig,
            settings.TWILIO_AUTH_TOKEN.strip(),
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid Twilio webhook signature.",
            )

    ws = await db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    call, agent_cfg = await register_inbound_call(
        db,
        workspace_id=workspace_id,
        provider="twilio",
        provider_call_sid=CallSid or None,
        from_number=From,
        to_number=To,
    )
    ai_disclosure = (
        agent_cfg.ai_disclosure_text
        if agent_cfg
        else "Hello, I am AI Connect, an AI assistant. I am not a human representative."
    )
    recording_disclosure = (
        agent_cfg.recording_disclosure_text
        if agent_cfg
        else "This call may be transcribed and recorded with your consent."
    )
    twiml = build_twilio_twiml(
        call_id=call.id,
        ai_disclosure=ai_disclosure,
        recording_disclosure=recording_disclosure,
    )
    return Response(content=twiml, media_type="application/xml")


@router.post("/voice/exotel/inbound")
async def exotel_inbound_webhook(
    workspace_id: UUID = Query(...),
    CallSid: str = Form(default=""),
    From: str = Form(...),
    To: str = Form(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ws = await db.scalar(select(Workspace).where(Workspace.id == workspace_id))
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    call, agent_cfg = await register_inbound_call(
        db,
        workspace_id=workspace_id,
        provider="exotel",
        provider_call_sid=CallSid or None,
        from_number=From,
        to_number=To,
    )
    return {
        "call_id": str(call.id),
        "stream_ws_url": f"/api/v1/voice/stream/{call.id}",
        "ai_disclosure": (
            agent_cfg.ai_disclosure_text if agent_cfg else "Hello, I am AI Connect, an AI assistant."
        ),
    }


@router.post("/workspaces/{workspace_id}/voice/outbound", response_model=CallResponse)
async def start_outbound_call(
    payload: OutboundCallRequest,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> CallResponse:
    settings = get_settings()
    agent_cfg = await db.scalar(
        select(AgentSettings).where(AgentSettings.workspace_id == ctx.workspace.id)
    )
    contact = None
    if payload.contact_id:
        contact = await db.scalar(
            select(Contact).where(
                Contact.id == payload.contact_id, Contact.workspace_id == ctx.workspace.id
            )
        )
        if contact and not contact.consent_voice:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Contact has not granted voice calling consent.",
            )

    from_number = (
        settings.TWILIO_PHONE_NUMBER.strip()
        if settings.VOICE_PROVIDER == "twilio"
        else settings.EXOTEL_CALLER_ID.strip()
    ) or "unconfigured"

    call = Call(
        workspace_id=ctx.workspace.id,
        contact_id=contact.id if contact else None,
        provider=settings.VOICE_PROVIDER,
        direction=CallDirection.OUTBOUND,
        from_number=from_number,
        to_number=payload.to_number.strip(),
        status=CallStatus.INITIATED,
        language=payload.language,
        ai_disclosed=True,
        recording_consent_granted=contact.consent_recording if contact else False,
        started_at=datetime.now(UTC),
    )
    db.add(call)
    await db.flush()

    ai_disclosure = (
        agent_cfg.ai_disclosure_text
        if agent_cfg
        else "Hello, I am AI Connect, an AI assistant. I am not a human representative."
    )
    recording_disclosure = (
        agent_cfg.recording_disclosure_text
        if agent_cfg
        else "This call may be transcribed and recorded with your consent."
    )

    try:
        provider_res = await initiate_outbound_provider_call(
            to_number=payload.to_number.strip(),
            call_id=call.id,
            ai_disclosure=ai_disclosure,
            recording_disclosure=recording_disclosure,
        )
    except VoiceProviderNotConfiguredError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "awaiting_configuration", "message": str(exc)},
        ) from exc

    call.provider_call_sid = provider_res.get("sid") or provider_res.get("Call", {}).get("Sid")
    call.status = CallStatus.RINGING
    await record_audit_log(
        db,
        action="voice.outbound_initiated",
        resource_type="call",
        resource_id=str(call.id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(call)
    return CallResponse.model_validate(call)


@router.post("/workspaces/{workspace_id}/voice/calls/{call_id}/consent", response_model=CallResponse)
async def update_call_consent(
    call_id: UUID,
    payload: CallConsentRequest,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> CallResponse:
    call = await db.scalar(
        select(Call).where(Call.id == call_id, Call.workspace_id == ctx.workspace.id)
    )
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Call not found.")
    call.recording_consent_granted = payload.recording_consent_granted
    await db.commit()
    await db.refresh(call)
    return CallResponse.model_validate(call)


@router.post("/workspaces/{workspace_id}/voice/calls/{call_id}/transfer", response_model=CallResponse)
async def transfer_call(
    call_id: UUID,
    payload: CallTransferRequest,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> CallResponse:
    call = await transfer_call_to_human(
        db,
        workspace_id=ctx.workspace.id,
        call_id=call_id,
        actor_user_id=ctx.user.id,
        target_phone=payload.target_phone,
    )
    return CallResponse.model_validate(call)


@router.websocket("/voice/stream/{call_id}")
async def bidirectional_voice_stream(websocket: WebSocket, call_id: UUID) -> None:
    """Real-time bidirectional WebSocket audio streaming endpoint (Twilio/Exotel compatible)."""
    await websocket.accept()
    session_factory = get_session_factory()
    async with session_factory() as db:
        call = await db.scalar(select(Call).where(Call.id == call_id))
        if call is None:
            await websocket.send_json({"event": "error", "message": "Call not found"})
            await websocket.close(code=1008)
            return

        call.status = CallStatus.IN_PROGRESS
        await db.commit()
        stream_sid: str | None = None

        try:
            while True:
                frame = await websocket.receive_json()
                event = frame.get("event")

                if event == "start":
                    stream_sid = frame.get("start", {}).get("streamSid") or frame.get("streamSid")
                    await websocket.send_json(
                        {
                            "event": "started",
                            "call_id": str(call.id),
                            "streamSid": stream_sid,
                            "ai_disclosed": call.ai_disclosed,
                        }
                    )
                elif event == "consent":
                    granted = bool(frame.get("granted", False))
                    call.recording_consent_granted = granted
                    await db.commit()
                    await websocket.send_json({"event": "consent_updated", "granted": granted})
                elif event == "media":
                    media_obj = frame.get("media", {})
                    transcript_text = frame.get("transcript_text")
                    if not transcript_text and media_obj.get("payload"):
                        transcript_text = await transcribe_audio_chunk(
                            media_obj["payload"],
                            mime_type=media_obj.get("mime_type", "audio/wav"),
                        )

                    if transcript_text:
                        ai_out = await append_transcript_and_respond(
                            db, call=call, caller_text=transcript_text
                        )
                        reply_text = ai_out.get("reply_text") or ""
                        # Emit bidirectional media/text response frame for TTS playback
                        await websocket.send_json(
                            {
                                "event": "media",
                                "streamSid": stream_sid,
                                "status": ai_out.get("status"),
                                "escalated": ai_out.get("escalated", False),
                                "reply_text": reply_text,
                                "media": {
                                    "payload": base64.b64encode(reply_text.encode("utf-8")).decode("ascii")
                                    if reply_text
                                    else ""
                                },
                            }
                        )
                elif event == "stop":
                    duration = int(frame.get("duration_seconds", 0))
                    updated = await finalize_call_summary(db, call=call, duration_seconds=duration)
                    await websocket.send_json(
                        {
                            "event": "stopped",
                            "call_id": str(updated.id),
                            "status": updated.status.value,
                            "summary": updated.summary,
                        }
                    )
                    break
        except WebSocketDisconnect:
            await finalize_call_summary(db, call=call)
