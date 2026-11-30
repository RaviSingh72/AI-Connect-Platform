from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class CallDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class CallStatus(StrEnum):
    INITIATED = "initiated"
    RINGING = "ringing"
    IN_PROGRESS = "in_progress"
    TRANSFERRED = "transferred"
    COMPLETED = "completed"
    FAILED = "failed"


class TranscriptSpeaker(StrEnum):
    CALLER = "caller"
    AI = "ai"
    HUMAN_AGENT = "human_agent"
    SYSTEM = "system"


class Call(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "calls"
    __table_args__ = (
        Index("ix_calls_workspace_created", "workspace_id", "created_at"),
        Index("ix_calls_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(32), default="twilio", nullable=False)
    provider_call_sid: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    direction: Mapped[CallDirection] = mapped_column(
        SAEnum(CallDirection, name="call_direction", values_callable=lambda e: [d.value for d in e]),
        nullable=False,
    )
    from_number: Mapped[str] = mapped_column(String(32), nullable=False)
    to_number: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[CallStatus] = mapped_column(
        SAEnum(CallStatus, name="call_status", values_callable=lambda e: [s.value for s in e]),
        default=CallStatus.INITIATED,
        nullable=False,
    )
    language: Mapped[str] = mapped_column(String(24), default="hinglish", nullable=False)
    ai_disclosed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    recording_consent_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    transferred_to_human: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)


class CallTranscript(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "call_transcripts"
    __table_args__ = (
        Index("ix_call_transcripts_call_seq", "call_id", "sequence_index"),
    )

    call_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    speaker: Mapped[TranscriptSpeaker] = mapped_column(
        SAEnum(
            TranscriptSpeaker,
            name="transcript_speaker",
            values_callable=lambda e: [s.value for s in e],
        ),
        nullable=False,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(24), default="hinglish", nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    sequence_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
