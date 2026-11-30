from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class PlanTier(StrEnum):
    FREE = "free"
    PERSONAL_PRO = "personal_pro"
    BUSINESS_STARTER = "business_starter"
    BUSINESS_SCALE = "business_scale"


class SubscriptionStatus(StrEnum):
    ACTIVE = "active"
    TRIALING = "trialing"
    PAST_DUE = "past_due"
    CANCELED = "canceled"


class Subscription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_subscription_workspace"),)

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_tier: Mapped[PlanTier] = mapped_column(
        SAEnum(PlanTier, name="plan_tier", values_callable=lambda e: [p.value for p in e]),
        default=PlanTier.FREE,
        nullable=False,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        SAEnum(
            SubscriptionStatus,
            name="subscription_status",
            values_callable=lambda e: [s.value for s in e],
        ),
        default=SubscriptionStatus.ACTIVE,
        nullable=False,
    )
    monthly_voice_minutes_limit: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    monthly_voice_minutes_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    monthly_whatsapp_messages_limit: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    monthly_whatsapp_messages_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    knowledge_docs_limit: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_customer_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_subscription_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
