from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_roles
from app.core.config import get_settings
from app.core.security import CredentialCipher
from app.db.models.contact import Contact
from app.db.models.conversation import ChannelType, Conversation
from app.db.models.whatsapp import (
    MessageDirection,
    MessageStatus,
    WhatsappAccount,
    WhatsappMessage,
)
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.schemas.whatsapp import (
    WhatsappAccountCreate,
    WhatsappAccountResponse,
    WhatsappConversationResponse,
    WhatsappMessageResponse,
    WhatsappSendRequest,
)
from app.services.audit_service import record_audit_log
from app.services.whatsapp_service import (
    WhatsappNotConfiguredError,
    process_meta_webhook_payload,
    resolve_whatsapp_credentials,
    send_meta_cloud_message,
    toggle_human_takeover,
    verify_meta_signature,
)

router = APIRouter(tags=["WhatsApp Cloud API"])


@router.get("/whatsapp/webhook")
async def verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    db: AsyncSession = Depends(get_db),
) -> Response:
    if hub_mode != "subscribe" or not hub_verify_token or not hub_challenge:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification query.")

    settings = get_settings()
    if settings.WHATSAPP_VERIFY_TOKEN and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        return Response(content=hub_challenge, media_type="text/plain")

    cipher = CredentialCipher()
    accounts = (
        await db.scalars(select(WhatsappAccount).where(WhatsappAccount.is_active.is_(True)))
    ).all()
    for acc in accounts:
        try:
            if cipher.decrypt(acc.verify_token_encrypted) == hub_verify_token:
                return Response(content=hub_challenge, media_type="text/plain")
        except Exception:
            continue

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verify token mismatch.")


@router.post("/whatsapp/webhook")
async def receive_whatsapp_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    raw_body = await request.body()
    payload = await request.json()
    signature = request.headers.get("X-Hub-Signature-256")

    settings = get_settings()
    app_secret = settings.WHATSAPP_APP_SECRET.strip()

    # Also check workspace-level app_secret if present on matching phone_number_id
    if not app_secret:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                pid = change.get("value", {}).get("metadata", {}).get("phone_number_id")
                if pid:
                    acc = await db.scalar(
                        select(WhatsappAccount).where(WhatsappAccount.phone_number_id == pid)
                    )
                    if acc and acc.app_secret_encrypted:
                        app_secret = CredentialCipher().decrypt(acc.app_secret_encrypted)
                        break

    if app_secret and not verify_meta_signature(raw_body, signature, app_secret):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Hub-Signature-256 webhook signature.",
        )

    return await process_meta_webhook_payload(db, payload)


@router.get(
    "/workspaces/{workspace_id}/whatsapp/accounts",
    response_model=list[WhatsappAccountResponse],
)
async def list_whatsapp_accounts(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[WhatsappAccountResponse]:
    rows = (
        await db.scalars(
            select(WhatsappAccount).where(WhatsappAccount.workspace_id == ctx.workspace.id)
        )
    ).all()
    return [WhatsappAccountResponse.model_validate(r) for r in rows]


@router.post(
    "/workspaces/{workspace_id}/whatsapp/accounts",
    response_model=WhatsappAccountResponse,
    status_code=status.HTTP_201_CREATED,
)
async def connect_whatsapp_account(
    payload: WhatsappAccountCreate,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> WhatsappAccountResponse:
    existing = await db.scalar(
        select(WhatsappAccount).where(
            WhatsappAccount.phone_number_id == payload.phone_number_id.strip()
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This WhatsApp Phone Number ID is already connected.",
        )

    cipher = CredentialCipher()
    account = WhatsappAccount(
        workspace_id=ctx.workspace.id,
        phone_number_id=payload.phone_number_id.strip(),
        waba_id=payload.waba_id.strip(),
        display_phone_number=payload.display_phone_number.strip(),
        verify_token_encrypted=cipher.encrypt(payload.verify_token),
        access_token_encrypted=cipher.encrypt(payload.access_token),
        app_secret_encrypted=cipher.encrypt(payload.app_secret) if payload.app_secret else None,
        status="configured",
        is_active=True,
    )
    db.add(account)
    await db.flush()
    await record_audit_log(
        db,
        action="whatsapp.account_connected",
        resource_type="whatsapp_account",
        resource_id=str(account.id),
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    await db.refresh(account)
    return WhatsappAccountResponse.model_validate(account)


@router.get(
    "/workspaces/{workspace_id}/whatsapp/conversations",
    response_model=list[WhatsappConversationResponse],
)
async def list_whatsapp_conversations(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[WhatsappConversationResponse]:
    rows = (
        await db.scalars(
            select(Conversation)
            .where(
                Conversation.workspace_id == ctx.workspace.id,
                Conversation.channel.in_([ChannelType.WHATSAPP, ChannelType.UNIFIED]),
            )
            .order_by(Conversation.last_message_at.desc())
        )
    ).all()
    return [WhatsappConversationResponse.model_validate(r) for r in rows]


@router.get(
    "/workspaces/{workspace_id}/whatsapp/conversations/{conversation_id}/messages",
    response_model=list[WhatsappMessageResponse],
)
async def list_conversation_messages(
    conversation_id: UUID,
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> list[WhatsappMessageResponse]:
    rows = (
        await db.scalars(
            select(WhatsappMessage)
            .where(
                WhatsappMessage.workspace_id == ctx.workspace.id,
                WhatsappMessage.conversation_id == conversation_id,
            )
            .order_by(WhatsappMessage.created_at.asc())
        )
    ).all()
    return [WhatsappMessageResponse.model_validate(r) for r in rows]


@router.post(
    "/workspaces/{workspace_id}/whatsapp/send",
    response_model=WhatsappMessageResponse,
)
async def send_whatsapp_message(
    payload: WhatsappSendRequest,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> WhatsappMessageResponse:
    try:
        account, phone_number_id, access_token = await resolve_whatsapp_credentials(
            db, ctx.workspace.id
        )
    except WhatsappNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "awaiting_configuration",
                "message": str(exc),
            },
        ) from exc

    meta_response = await send_meta_cloud_message(
        phone_number_id=phone_number_id,
        access_token=access_token,
        to_wa_id=payload.to_phone_e164,
        message_type=payload.message_type,
        text=payload.text,
        template_name=payload.template_name,
        template_language=payload.template_language,
        template_components=payload.template_components,
        media_url=payload.media_url,
    )
    provider_msg_id = (meta_response.get("messages") or [{}])[0].get("id")

    contact = await db.scalar(
        select(Contact).where(
            Contact.workspace_id == ctx.workspace.id,
            Contact.phone_e164 == payload.to_phone_e164.strip(),
        )
    )
    msg = WhatsappMessage(
        workspace_id=ctx.workspace.id,
        whatsapp_account_id=account.id if account else None,
        conversation_id=payload.conversation_id,
        contact_id=contact.id if contact else None,
        provider_message_id=provider_msg_id,
        direction=MessageDirection.OUTBOUND,
        message_type=payload.message_type,
        body=payload.text or payload.template_name,
        media_url=payload.media_url,
        template_name=payload.template_name,
        status=MessageStatus.SENT,
        raw_payload=meta_response,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return WhatsappMessageResponse.model_validate(msg)


@router.post(
    "/workspaces/{workspace_id}/whatsapp/conversations/{conversation_id}/takeover",
    response_model=WhatsappConversationResponse,
)
async def enable_human_takeover(
    conversation_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> WhatsappConversationResponse:
    conv = await toggle_human_takeover(
        db,
        workspace_id=ctx.workspace.id,
        conversation_id=conversation_id,
        actor_user_id=ctx.user.id,
        takeover=True,
    )
    return WhatsappConversationResponse.model_validate(conv)


@router.post(
    "/workspaces/{workspace_id}/whatsapp/conversations/{conversation_id}/release",
    response_model=WhatsappConversationResponse,
)
async def release_human_takeover(
    conversation_id: UUID,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.AGENT)
    ),
    db: AsyncSession = Depends(get_db),
) -> WhatsappConversationResponse:
    conv = await toggle_human_takeover(
        db,
        workspace_id=ctx.workspace.id,
        conversation_id=conversation_id,
        actor_user_id=ctx.user.id,
        takeover=False,
    )
    return WhatsappConversationResponse.model_validate(conv)
