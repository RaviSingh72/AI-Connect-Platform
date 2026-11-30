from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.conversation import ConversationStatus
from app.db.models.whatsapp import MessageDirection, MessageStatus, MessageType


class WhatsappAccountCreate(BaseModel):
    phone_number_id: str = Field(min_length=3, max_length=80)
    waba_id: str = Field(min_length=3, max_length=80)
    display_phone_number: str = Field(min_length=6, max_length=32)
    verify_token: str = Field(min_length=4, max_length=120)
    access_token: str = Field(min_length=10, max_length=500)
    app_secret: str | None = Field(default=None, max_length=256)


class WhatsappAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    phone_number_id: str
    waba_id: str
    display_phone_number: str
    status: str
    is_active: bool
    created_at: datetime


class WhatsappSendRequest(BaseModel):
    to_phone_e164: str = Field(min_length=6, max_length=32)
    message_type: MessageType = MessageType.TEXT
    text: str | None = Field(default=None, max_length=4096)
    template_name: str | None = Field(default=None, max_length=120)
    template_language: str = Field(default="en_US", max_length=24)
    template_components: list[dict] = Field(default_factory=list)
    media_url: str | None = None
    conversation_id: UUID | None = None


class WhatsappMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    conversation_id: UUID | None
    contact_id: UUID | None
    provider_message_id: str | None
    direction: MessageDirection
    message_type: MessageType
    body: str | None
    media_url: str | None
    media_mime_type: str | None
    template_name: str | None
    status: MessageStatus
    error_message: str | None
    created_at: datetime


class WhatsappConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    contact_id: UUID | None
    status: ConversationStatus
    language: str
    summary: str | None
    last_message_at: datetime
