from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.agent_settings import AgentSettings
from app.db.models.subscription import PlanTier, Subscription, SubscriptionStatus
from app.db.models.workspace import WorkspaceMode


async def provision_workspace_defaults(
    db: AsyncSession,
    *,
    workspace_id: UUID,
    workspace_name: str,
    mode: WorkspaceMode,
) -> None:
    """Create default AgentSettings and Free Subscription for a new workspace."""
    settings = AgentSettings(
        workspace_id=workspace_id,
        assistant_name=f"{workspace_name} AI",
        default_language="hinglish",
        supported_languages=["en", "hi", "hinglish", "bhojpuri"],
        require_manual_approval=(mode == WorkspaceMode.PERSONAL),
        auto_reply_whatsapp=True,
        auto_answer_voice=True,
        business_profile={"business_name": workspace_name} if mode == WorkspaceMode.BUSINESS else {},
    )
    sub = Subscription(
        workspace_id=workspace_id,
        plan_tier=PlanTier.FREE,
        status=SubscriptionStatus.ACTIVE,
        monthly_voice_minutes_limit=60,
        monthly_whatsapp_messages_limit=500,
        knowledge_docs_limit=10,
    )
    db.add(settings)
    db.add(sub)
    await db.flush()
