from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class AgentSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "agent_settings"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_agent_settings_workspace"),)

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assistant_name: Mapped[str] = mapped_column(String(80), default="AI Connect Assistant", nullable=False)
    default_language: Mapped[str] = mapped_column(String(24), default="hinglish", nullable=False)
    supported_languages: Mapped[list] = mapped_column(
        JSONType, default=lambda: ["en", "hi", "hinglish", "bhojpuri"], nullable=False
    )
    ai_disclosure_text: Mapped[str] = mapped_column(
        String(320),
        default="Hello, I am AI Connect, an AI assistant. I am not a human representative.",
        nullable=False,
    )
    recording_disclosure_text: Mapped[str] = mapped_column(
        String(320),
        default="This call may be transcribed and recorded with your consent to assist you better.",
        nullable=False,
    )
    require_manual_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_reply_whatsapp: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_answer_voice: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    escalation_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    system_prompt_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_profile: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
