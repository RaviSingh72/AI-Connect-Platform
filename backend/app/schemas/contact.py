from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ContactCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=140)
    phone_e164: str = Field(min_length=6, max_length=32)
    whatsapp_wa_id: str | None = Field(default=None, max_length=64)
    email: EmailStr | None = None
    language_pref: str = Field(default="hinglish", max_length=24)
    is_authorized: bool = True
    consent_voice: bool = True
    consent_whatsapp: bool = True
    consent_recording: bool = False
    tags: list[str] = Field(default_factory=list)
    notes: str | None = None


class ContactUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=140)
    phone_e164: str | None = Field(default=None, min_length=6, max_length=32)
    whatsapp_wa_id: str | None = Field(default=None, max_length=64)
    email: EmailStr | None = None
    language_pref: str | None = Field(default=None, max_length=24)
    is_authorized: bool | None = None
    consent_voice: bool | None = None
    consent_whatsapp: bool | None = None
    consent_recording: bool | None = None
    tags: list[str] | None = None
    notes: str | None = None


class ContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    full_name: str
    phone_e164: str
    whatsapp_wa_id: str | None
    email: EmailStr | None
    language_pref: str
    is_authorized: bool
    consent_voice: bool
    consent_whatsapp: bool
    consent_recording: bool
    tags: list[str]
    notes: str | None
    created_at: datetime
    updated_at: datetime
