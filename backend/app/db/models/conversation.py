from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ChannelType(StrEnum):
    VOICE = "voice"
    WHATSAPP = "whatsapp"
    UNIFIED = "unified"


class ConversationStatus(StrEnum):
    ACTIVE = "active"
    HUMAN_TAKEOVER = "human_takeover"
    CLOSED = "closed"


class Conversation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_workspace_contact", "workspace_id", "contact_id"),
        Index("ix_conversations_workspace_status", "workspace_id", "status"),
    )

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    channel: Mapped[ChannelType] = mapped_column(
        SAEnum(ChannelType, name="channel_type", values_callable=lambda e: [c.value for c in e]),
        default=ChannelType.UNIFIED,
        nullable=False,
    )
    status: Mapped[ConversationStatus] = mapped_column(
        SAEnum(
            ConversationStatus,
            name="conversation_status",
            values_callable=lambda e: [s.value for s in e],
        ),
        default=ConversationStatus.ACTIVE,
        nullable=False,
    )
    assigned_member_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspace_members.id", ondelete="SET NULL"), nullable=True
    )
    language: Mapped[str] = mapped_column(String(24), default="hinglish", nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    context_json: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
