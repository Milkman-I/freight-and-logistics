from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Dialect,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    TypeDecorator,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeEngine

from app.core.enums import (
    AccountType,
    EndorsementStatus,
    KycStatus,
    NetworkFamily,
    RfiStatus,
    SubmissionStatus,
    TosStatus,
    TransferDirection,
    TransferStatus,
    UserStatus,
    VirtualAccountStatus,
    WalletKind,
)

_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")
_BIGINT_PK_TYPE = BigInteger().with_variant(Integer(), "sqlite")


# --- Column Helpers ---


def _in_check(column: str, enum_cls: type[StrEnum]) -> str:
    """Build a SQL IN (...) predicate from a StrEnum's values."""
    values = ", ".join(f"'{member.value}'" for member in enum_cls)
    return f"{column} IN ({values})"


class _SqliteNumeric(TypeDecorator[Decimal]):
    """Avoid binary-float trailing-digit noise when reading SQLite NUMERIC into Decimal."""

    impl = Numeric
    cache_ok = True

    def __init__(self, precision: int, scale: int) -> None:
        super().__init__(precision=precision, scale=scale, asdecimal=False)

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> float | None:
        if value is None:
            return None
        return float(value)

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))


def _numeric(precision: int, scale: int) -> TypeEngine[Decimal]:
    """Return Numeric(precision, scale) with clean Decimal round-tripping on SQLite."""
    return Numeric(precision, scale).with_variant(_SqliteNumeric(precision, scale), "sqlite")


def _utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


# --- Identity & Auth ---


class Base(DeclarativeBase):
    """Declarative base for all F&L SQLAlchemy ORM models."""


class Profile(Base):
    """Canonical user account and Due onboarding/compliance profile."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(
            f"account_type IS NULL OR {_in_check('account_type', AccountType)}",
            name="profiles_account_type_check",
        ),
        CheckConstraint(
            "country IS NULL OR length(country) = 2",
            name="profiles_country_check",
        ),
        CheckConstraint(
            _in_check("kyc_status", KycStatus),
            name="profiles_kyc_status_check",
        ),
        CheckConstraint(
            _in_check("tos_status", TosStatus),
            name="profiles_tos_status_check",
        ),
        CheckConstraint(
            _in_check("status", UserStatus),
            name="profiles_status_check",
        ),
        CheckConstraint(
            "app_fee_bps >= -1000 AND app_fee_bps <= 10000",
            name="profiles_app_fee_bps_check",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_email: Mapped[str] = mapped_column(Text, nullable=False, unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    must_reset_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    full_name: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    account_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_account_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)
    kyc_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=KycStatus.NOT_STARTED.value,
        server_default=KycStatus.NOT_STARTED.value,
    )
    tos_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=TosStatus.PENDING.value,
        server_default=TosStatus.PENDING.value,
    )
    tos_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    tos_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    tos_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_kyc_event_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_tos_event_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=UserStatus.ACTIVE.value,
        server_default=UserStatus.ACTIVE.value,
    )
    app_fee_bps: Mapped[int] = mapped_column(
        Integer, nullable=False, default=250, server_default="250"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class RefreshToken(Base):
    """Hashed rotating refresh token belonging to a token family."""

    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    family_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )


class PasswordResetToken(Base):
    """Single-use hashed password reset token."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )


# --- Wallets & Compliance ---


class Wallet(Base):
    """User external crypto wallet linked to Due."""

    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint(_in_check("kind", WalletKind), name="wallets_kind_check"),
        CheckConstraint(
            _in_check("network_family", NetworkFamily),
            name="wallets_network_family_check",
        ),
        UniqueConstraint("user_id", "address", name="wallets_user_address_uidx"),
        Index("wallets_user_created_idx", "user_id", "created_at"),
        Index(
            "wallets_one_primary_per_user_uidx",
            "user_id",
            unique=True,
            sqlite_where=text("is_primary = 1"),
            postgresql_where=text("is_primary IS TRUE"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    due_wallet_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    network_family: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=NetworkFamily.EVM.value,
        server_default=NetworkFamily.EVM.value,
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class Endorsement(Base):
    """Payment rail endorsement status tracked per user and rail code."""

    __tablename__ = "endorsements"
    __table_args__ = (
        CheckConstraint(
            _in_check("status", EndorsementStatus),
            name="endorsements_status_check",
        ),
        UniqueConstraint("user_id", "code", name="endorsements_user_code_uidx"),
    )

    id: Mapped[int] = mapped_column(
        _BIGINT_PK_TYPE, Identity(), primary_key=True, autoincrement=True
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=EndorsementStatus.REQUESTED.value,
        server_default=EndorsementStatus.REQUESTED.value,
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class InformationRequest(Base):
    """Due Request-for-Information (RFI) compliance task."""

    __tablename__ = "information_requests"
    __table_args__ = (
        CheckConstraint("attempt_count >= 1", name="information_requests_attempt_count_check"),
        Index("information_requests_user_status_idx", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(
        _BIGINT_PK_TYPE, Identity(), primary_key=True, autoincrement=True
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    due_rfi_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    preset_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject_kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_submission_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=RfiStatus.REQUESTED.value,
        server_default=RfiStatus.REQUESTED.value,
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class ComplianceSubmission(Base):
    """Due hosted compliance submission linked to onboarding or RFIs."""

    __tablename__ = "compliance_submissions"
    __table_args__ = (
        CheckConstraint(
            _in_check("status", SubmissionStatus),
            name="compliance_submissions_status_check",
        ),
        Index("compliance_submissions_user_status_idx", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(
        _BIGINT_PK_TYPE, Identity(), primary_key=True, autoincrement=True
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    due_submission_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    due_rfi_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    preset_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject_kind: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_video_id: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=SubmissionStatus.OPEN.value,
        server_default=SubmissionStatus.OPEN.value,
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


# --- Payments & Transfers ---


class VirtualAccount(Base):
    """Fiat virtual account bridging incoming bank transfers to a crypto wallet."""

    __tablename__ = "virtual_accounts"
    __table_args__ = (
        CheckConstraint(
            _in_check("status", VirtualAccountStatus),
            name="virtual_accounts_status_check",
        ),
        Index("virtual_accounts_user_created_idx", "user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    wallet_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("wallets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    due_va_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)
    due_va_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    schema_in: Mapped[str] = mapped_column(Text, nullable=False)
    currency_in: Mapped[str] = mapped_column(Text, nullable=False)
    rail_out: Mapped[str] = mapped_column(Text, nullable=False)
    currency_out: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    routing_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    iban: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    beneficiary_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(_JSON_TYPE, nullable=True)
    is_named: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=VirtualAccountStatus.PENDING.value,
        server_default=VirtualAccountStatus.PENDING.value,
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class Recipient(Base):
    """Saved payout recipient (bank or crypto destination) synced with Due."""

    __tablename__ = "recipients"
    __table_args__ = (
        Index("recipients_user_active_created_idx", "user_id", "is_active", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    due_recipient_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    label: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    schema: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    is_external: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    details: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


class Transfer(Base):
    """Inbound or outbound transfer record synchronized with Due."""

    __tablename__ = "transfers"
    __table_args__ = (
        CheckConstraint(
            _in_check("direction", TransferDirection),
            name="transfers_direction_check",
        ),
        CheckConstraint("amount >= 0", name="transfers_amount_check"),
        CheckConstraint("fee >= 0", name="transfers_fee_check"),
        CheckConstraint("app_fee >= 0", name="transfers_app_fee_check"),
        CheckConstraint(
            "usd_equivalent IS NULL OR usd_equivalent >= 0",
            name="transfers_usd_equivalent_check",
        ),
        Index("transfers_user_created_idx", "user_id", "created_at"),
        Index(
            "transfers_user_external_id_uidx",
            "user_id",
            "external_id",
            unique=True,
            sqlite_where=text("external_id IS NOT NULL"),
            postgresql_where=text("external_id IS NOT NULL"),
        ),
        Index(
            "transfers_user_outbound_created_idx",
            "user_id",
            "created_at",
            sqlite_where=text("direction = 'out'"),
            postgresql_where=text("direction = 'out'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    wallet_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("wallets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    recipient_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("recipients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    due_transfer_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    external_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(
        _numeric(36, 18), nullable=False, default=Decimal("0"), server_default="0"
    )
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    source_currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    destination_currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    rail: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default=TransferStatus.AWAITING_FUNDS.value,
        server_default=TransferStatus.AWAITING_FUNDS.value,
    )
    fx_rate: Mapped[Decimal | None] = mapped_column(_numeric(24, 10), nullable=True)
    fee: Mapped[Decimal] = mapped_column(
        _numeric(36, 18), nullable=False, default=Decimal("0"), server_default="0"
    )
    app_fee: Mapped[Decimal] = mapped_column(
        _numeric(36, 18), nullable=False, default=Decimal("0"), server_default="0"
    )
    usd_equivalent: Mapped[Decimal | None] = mapped_column(_numeric(36, 18), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    counterparty: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    category: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )


# --- Webhooks ---


class WebhookEvent(Base):
    """Deduplication and audit log for inbound Due Network webhooks."""

    __tablename__ = "webhook_events"
    __table_args__ = (Index("webhook_events_kind_created_idx", "kind", "created_at"),)

    id: Mapped[int] = mapped_column(
        _BIGINT_PK_TYPE, Identity(), primary_key=True, autoincrement=True
    )
    provider_event_id: Mapped[str | None] = mapped_column(Text, nullable=True, unique=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=func.now()
    )
