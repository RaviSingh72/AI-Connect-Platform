from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_workspace_context, require_workspace_roles
from app.db.models.subscription import PlanTier, Subscription, SubscriptionStatus
from app.db.models.workspace import WorkspaceRole
from app.db.session import get_db
from app.services.audit_service import record_audit_log
from app.services.workspace_defaults import provision_workspace_defaults

router = APIRouter(tags=["Subscriptions & Billing"])

PLAN_CATALOG = {
    PlanTier.FREE: {
        "name": "Free Starter",
        "monthly_price_inr": 0,
        "voice_minutes": 60,
        "whatsapp_messages": 500,
        "knowledge_docs": 10,
    },
    PlanTier.PERSONAL_PRO: {
        "name": "Personal Pro",
        "monthly_price_inr": 499,
        "voice_minutes": 300,
        "whatsapp_messages": 3000,
        "knowledge_docs": 50,
    },
    PlanTier.BUSINESS_STARTER: {
        "name": "Business Starter",
        "monthly_price_inr": 1999,
        "voice_minutes": 1500,
        "whatsapp_messages": 15000,
        "knowledge_docs": 250,
    },
    PlanTier.BUSINESS_SCALE: {
        "name": "Business Scale",
        "monthly_price_inr": 5999,
        "voice_minutes": 6000,
        "whatsapp_messages": 75000,
        "knowledge_docs": 1000,
    },
}


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    plan_tier: PlanTier
    status: SubscriptionStatus
    monthly_voice_minutes_limit: int
    monthly_voice_minutes_used: int
    monthly_whatsapp_messages_limit: int
    monthly_whatsapp_messages_used: int
    knowledge_docs_limit: int
    current_period_start: datetime


class PlanChangeRequest(BaseModel):
    plan_tier: PlanTier


@router.get("/billing/plans")
async def list_plans() -> list[dict]:
    return [{"tier": tier.value, **meta} for tier, meta in PLAN_CATALOG.items()]


@router.get("/workspaces/{workspace_id}/subscription", response_model=SubscriptionResponse)
async def get_subscription(
    ctx: WorkspaceContext = Depends(get_workspace_context),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionResponse:
    sub = await db.scalar(
        select(Subscription).where(Subscription.workspace_id == ctx.workspace.id)
    )
    if sub is None:
        await provision_workspace_defaults(
            db,
            workspace_id=ctx.workspace.id,
            workspace_name=ctx.workspace.name,
            mode=ctx.workspace.mode,
        )
        await db.commit()
        sub = await db.scalar(
            select(Subscription).where(Subscription.workspace_id == ctx.workspace.id)
        )
    assert sub is not None
    return SubscriptionResponse.model_validate(sub)


@router.post("/workspaces/{workspace_id}/subscription/checkout")
async def create_checkout_session(
    payload: PlanChangeRequest,
    request: Request,
    ctx: WorkspaceContext = Depends(
        require_workspace_roles(WorkspaceRole.OWNER, WorkspaceRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if payload.plan_tier == PlanTier.FREE:
        sub = await db.scalar(
            select(Subscription).where(Subscription.workspace_id == ctx.workspace.id)
        )
        if sub:
            spec = PLAN_CATALOG[PlanTier.FREE]
            sub.plan_tier = PlanTier.FREE
            sub.monthly_voice_minutes_limit = spec["voice_minutes"]
            sub.monthly_whatsapp_messages_limit = spec["whatsapp_messages"]
            sub.knowledge_docs_limit = spec["knowledge_docs"]
            await record_audit_log(
                db,
                action="subscription.downgraded_free",
                resource_type="subscription",
                resource_id=str(sub.id),
                workspace_id=ctx.workspace.id,
                user_id=ctx.user.id,
                ip_address=request.client.host if request.client else None,
            )
            await db.commit()
        return {"status": "active", "plan_tier": PlanTier.FREE.value}

    # Paid billing gateway credentials (Stripe / Razorpay) are not configured by default
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "status": "awaiting_configuration",
            "message": "Payment gateway (Stripe/Razorpay) credentials are awaiting configuration for paid plan checkout.",
            "requested_plan": payload.plan_tier.value,
        },
    )
