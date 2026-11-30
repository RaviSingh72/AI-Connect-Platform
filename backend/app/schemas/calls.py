from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.db.models.call import CallDirection, CallStatus, TranscriptSpeaker


class CallTranscriptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    call_id: UUID
    speaker: TranscriptSpeaker
    text: str
    language: str
    confidence: float | None
    sequence_index: int
    created_at: datetime


class CallResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    contact_id: UUID | None
    conversation_id: UUID | None
    provider: str
    provider_call_sid: str | None
    direction: CallDirection
    from_number: str
    to_number: str
    status: CallStatus
    language: str
    ai_disclosed: bool
    recording_consent_granted: bool
    transferred_to_human: bool
    duration_seconds: int
    started_at: datetime | None
    ended_at: datetime | None
    summary: str | None
    created_at: datetime
