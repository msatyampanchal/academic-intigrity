"""Plans, subscriptions, payments and the credit ledger (schema in Phase 1, behaviour in Phase 6)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import CreditReason, PaymentProvider, PaymentStatus, SubscriptionStatus


class SubscriptionPlan(IdMixin, TimestampMixin, Base):
    __tablename__ = "subscription_plans"

    key: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3))
    price_minor: Mapped[int]  # paise / cents; never floats for money
    monthly_credits: Mapped[int]
    entitlements: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))

    __table_args__ = (CheckConstraint("price_minor >= 0 AND monthly_credits >= 0", name="non_negative"),)


class Subscription(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"

    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subscription_plans.id"), index=True)
    status: Mapped[SubscriptionStatus] = mapped_column(str_enum(SubscriptionStatus, "subscription_status"))
    provider: Mapped[PaymentProvider | None] = mapped_column(str_enum(PaymentProvider, "payment_provider"))
    provider_subscription_id: Mapped[str | None] = mapped_column(String(120))
    current_period_start: Mapped[datetime]
    current_period_end: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]

    __table_args__ = (UniqueConstraint("provider", "provider_subscription_id"),)


class Payment(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "payments"

    subscription_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subscriptions.id"), index=True)
    provider: Mapped[PaymentProvider] = mapped_column(str_enum(PaymentProvider, "payment_provider"))
    provider_payment_id: Mapped[str] = mapped_column(String(120))  # unique: webhook replays are idempotent
    status: Mapped[PaymentStatus] = mapped_column(str_enum(PaymentStatus, "payment_status"))
    amount_minor: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))

    __table_args__ = (UniqueConstraint("provider", "provider_payment_id"),)


class CreditTransaction(IdMixin, TenantMixin, Base):
    """Append-only ledger. Balance = SUM(amount); there is no mutable balance column to drift."""

    __tablename__ = "credit_transactions"

    amount: Mapped[int]
    reason: Mapped[CreditReason] = mapped_column(str_enum(CreditReason, "credit_reason"))
    analysis_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("analysis_jobs.id"), index=True)
    payment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payments.id"))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (CheckConstraint("amount <> 0", name="non_zero"),)
