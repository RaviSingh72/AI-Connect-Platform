from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.models.workspace import WorkspaceMode, WorkspaceRole


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    mode: WorkspaceMode
    timezone: str = Field(default="Asia/Kolkata", max_length=64)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    mode: WorkspaceMode
    owner_id: UUID
    timezone: str
    is_active: bool
    role: WorkspaceRole | None = None
    created_at: datetime


class WorkspaceMemberAdd(BaseModel):
    email: EmailStr
    role: WorkspaceRole = WorkspaceRole.AGENT
    permissions: dict = Field(default_factory=dict)


class WorkspaceMemberUpdate(BaseModel):
    role: WorkspaceRole | None = None
    permissions: dict | None = None
    is_active: bool | None = None


class WorkspaceMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    user_id: UUID
    user_email: EmailStr | None = None
    user_full_name: str | None = None
    role: WorkspaceRole
    permissions: dict
    is_active: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID | None
    user_id: UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    ip_address: str | None
    details: dict
    created_at: datetime
