from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentSettingsUpdate(BaseModel):
    assistant_name: str | None = Field(default=None, min_length=2, max_length=80)
    default_language: str | None = Field(default=None, max_length=24)
    supported_languages: list[str] | None = None
    ai_disclosure_text: str | None = Field(default=None, max_length=320)
    recording_disclosure_text: str | None = Field(default=None, max_length=320)
    require_manual_approval: bool | None = None
    auto_reply_whatsapp: bool | None = None
    auto_answer_voice: bool | None = None
    escalation_phone: str | None = Field(default=None, max_length=32)
    system_prompt_override: str | None = None
    business_profile: dict | None = None


class AgentSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    assistant_name: str
    default_language: str
    supported_languages: list[str]
    ai_disclosure_text: str
    recording_disclosure_text: str
    require_manual_approval: bool
    auto_reply_whatsapp: bool
    auto_answer_voice: bool
    escalation_phone: str | None
    system_prompt_override: str | None
    business_profile: dict
    updated_at: datetime
