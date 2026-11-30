from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_roles
from app.db.models.contact import Contact
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.schemas.contact import ContactCreate, ContactResponse, ContactUpdate
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/workspaces/{workspace_id}/contacts", tags=["Contacts"])


@router.get("", response_model=list[ContactResponse])
async def list_contacts(
    search: str | None = Query(default=None, max_length=120),
    authorized_only: bool = Query(default=False),
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[ContactResponse]:
    stmt = select(Contact).where(Contact.workspace_id == ctx.workspace.id)
    if authorized_only:
        stmt = stmt.where(Contact.is_authorized.is_(True))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Contact.full_name.ilike(pattern),
                Contact.phone_e164.ilike(pattern),
                Contact.email.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Contact.full_name.asc())
    contacts = (await db.scalars(stmt)).all()
    return [ContactResponse.model_validate(c) for c in contacts]


@router.post("", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
async def create_contact(
    payload: ContactCreate,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> ContactResponse:
    existing = await db.scalar(
        select(Contact).where(
            Contact.workspace_id == ctx.workspace.id,
            Contact.phone_e164 == payload.phone_e164.strip(),
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A contact with this phone number already exists in the workspace.",
        )

    contact = Contact(
        workspace_id=ctx.workspace.id,
        full_name=payload.full_name.strip(),
        phone_e164=payload.phone_e164.strip(),
        whatsapp_wa_id=payload.whatsapp_wa_id.strip() if payload.whatsapp_wa_id else None,
        email=payload.email.lower().strip() if payload.email else None,
        language_pref=payload.language_pref,
        is_authorized=payload.is_authorized,
        consent_voice=payload.consent_voice,
        consent_whatsapp=payload.consent_whatsapp,
        consent_recording=payload.consent_recording,
        tags=payload.tags,
        notes=payload.notes,
    )
    db.add(contact)
    await db.flush()
    await record_audit_log(
        db,
        action="contact.created",
        resource_type="contact",
        resource_id=str(contact.id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(contact)
    return ContactResponse.model_validate(contact)


@router.patch("/{contact_id}", response_model=ContactResponse)
async def update_contact(
    contact_id: UUID,
    payload: ContactUpdate,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> ContactResponse:
    contact = await db.scalar(
        select(Contact).where(
            Contact.id == contact_id, Contact.workspace_id == ctx.workspace.id
        )
    )
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(contact, field, value)

    await record_audit_log(
        db,
        action="contact.updated",
        resource_type="contact",
        resource_id=str(contact.id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(contact)
    return ContactResponse.model_validate(contact)


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact(
    contact_id: UUID,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> None:
    contact = await db.scalar(
        select(Contact).where(
            Contact.id == contact_id, Contact.workspace_id == ctx.workspace.id
        )
    )
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
    await db.delete(contact)
    await record_audit_log(
        db,
        action="contact.deleted",
        resource_type="contact",
        resource_id=str(contact_id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
