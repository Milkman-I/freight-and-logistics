"""Initial native PostgreSQL schema for F&L backend.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27 00:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
_BIGINT_PK_TYPE = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    """Create all 10 baseline tables, constraints, and indexes."""
    op.create_table(
        "profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("canonical_email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column(
            "must_reset_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("full_name", sa.Text(), nullable=False, server_default=""),
        sa.Column("account_type", sa.Text(), nullable=True),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("due_account_id", sa.Text(), nullable=True, unique=True),
        sa.Column("kyc_status", sa.Text(), nullable=False, server_default="not_started"),
        sa.Column("tos_status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("tos_token", sa.Text(), nullable=True),
        sa.Column("tos_link", sa.Text(), nullable=True),
        sa.Column("tos_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("app_fee_bps", sa.Integer(), nullable=False, server_default="250"),
        sa.Column("app_fee_amount", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "account_type IS NULL OR account_type IN ('individual', 'business')",
            name="profiles_account_type_check",
        ),
        sa.CheckConstraint(
            "country IS NULL OR length(country) = 2",
            name="profiles_country_check",
        ),
        sa.CheckConstraint(
            "kyc_status IN ('not_started', 'incomplete', 'under_review', 'approved', 'rejected')",
            name="profiles_kyc_status_check",
        ),
        sa.CheckConstraint(
            "tos_status IN ('pending', 'accepted')",
            name="profiles_tos_status_check",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'deactivated')",
            name="profiles_status_check",
        ),
        sa.CheckConstraint(
            "app_fee_bps >= -1000 AND app_fee_bps <= 10000",
            name="profiles_app_fee_bps_check",
        ),
        sa.CheckConstraint(
            "app_fee_amount >= 0",
            name="profiles_app_fee_amount_check",
        ),
    )
    op.create_index("ix_profiles_canonical_email", "profiles", ["canonical_email"], unique=True)

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("family_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    op.create_table(
        "wallets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("due_wallet_id", sa.Text(), nullable=True, unique=True),
        sa.Column("due_vault_key_id", sa.Text(), nullable=True, unique=True),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("network_family", sa.Text(), nullable=False, server_default="evm"),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("kind IN ('due_vault', 'external')", name="wallets_kind_check"),
        sa.CheckConstraint(
            "network_family IN ('evm', 'starknet')",
            name="wallets_network_family_check",
        ),
        sa.UniqueConstraint("user_id", "address", name="wallets_user_address_uidx"),
    )
    op.create_index("wallets_user_created_idx", "wallets", ["user_id", "created_at"])
    op.create_index(
        "wallets_one_vault_per_user_uidx",
        "wallets",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("kind = 'due_vault'"),
        postgresql_where=sa.text("kind = 'due_vault'"),
    )
    op.create_index(
        "wallets_one_primary_per_user_uidx",
        "wallets",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("is_primary = 1"),
        postgresql_where=sa.text("is_primary IS TRUE"),
    )

    op.create_table(
        "endorsements",
        sa.Column(
            "id",
            _BIGINT_PK_TYPE,
            sa.Identity(),
            primary_key=True,
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="requested"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('requested', 'processing', 'awaiting_approval', 'approved', "
            "'processing_error', 'rejected', 'revoked')",
            name="endorsements_status_check",
        ),
        sa.UniqueConstraint("user_id", "code", name="endorsements_user_code_uidx"),
    )
    op.create_index("ix_endorsements_user_id", "endorsements", ["user_id"])

    op.create_table(
        "information_requests",
        sa.Column(
            "id",
            _BIGINT_PK_TYPE,
            sa.Identity(),
            primary_key=True,
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("due_rfi_id", sa.Text(), nullable=False, unique=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("preset_code", sa.Text(), nullable=True),
        sa.Column("subject_kind", sa.Text(), nullable=True),
        sa.Column("subject_id", sa.Text(), nullable=True),
        sa.Column("active_submission_id", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.Text(), nullable=False, server_default="requested"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("attempt_count >= 1", name="information_requests_attempt_count_check"),
    )
    op.create_index(
        "information_requests_user_status_idx",
        "information_requests",
        ["user_id", "status"],
    )

    op.create_table(
        "compliance_submissions",
        sa.Column(
            "id",
            _BIGINT_PK_TYPE,
            sa.Identity(),
            primary_key=True,
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("due_submission_id", sa.Text(), nullable=False, unique=True),
        sa.Column("due_rfi_id", sa.Text(), nullable=True),
        sa.Column("preset_code", sa.Text(), nullable=True),
        sa.Column("subject_kind", sa.Text(), nullable=True),
        sa.Column("is_video_id", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'processing', 'completed')",
            name="compliance_submissions_status_check",
        ),
    )
    op.create_index(
        "compliance_submissions_user_status_idx",
        "compliance_submissions",
        ["user_id", "status"],
    )

    op.create_table(
        "virtual_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "wallet_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("wallets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("due_va_id", sa.Text(), nullable=True, unique=True),
        sa.Column("due_va_key", sa.Text(), nullable=False, unique=True),
        sa.Column("schema_in", sa.Text(), nullable=False),
        sa.Column("currency_in", sa.Text(), nullable=False),
        sa.Column("rail_out", sa.Text(), nullable=False),
        sa.Column("currency_out", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("routing_number", sa.Text(), nullable=True),
        sa.Column("account_number", sa.Text(), nullable=True),
        sa.Column("iban", sa.Text(), nullable=True),
        sa.Column("bank_name", sa.Text(), nullable=True),
        sa.Column("beneficiary_name", sa.Text(), nullable=True),
        sa.Column("details", _JSON_TYPE, nullable=True),
        sa.Column("is_named", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'failed', 'deactivated')",
            name="virtual_accounts_status_check",
        ),
    )
    op.create_index("ix_virtual_accounts_wallet_id", "virtual_accounts", ["wallet_id"])
    op.create_index(
        "virtual_accounts_user_created_idx",
        "virtual_accounts",
        ["user_id", "created_at"],
    )

    op.create_table(
        "recipients",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("due_recipient_id", sa.Text(), nullable=False, unique=True),
        sa.Column("label", sa.Text(), nullable=False, server_default=""),
        sa.Column("schema", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_external", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("details", _JSON_TYPE, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "recipients_user_active_created_idx",
        "recipients",
        ["user_id", "is_active", "created_at"],
    )

    op.create_table(
        "transfers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "wallet_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("wallets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "recipient_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("recipients.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("due_transfer_id", sa.Text(), nullable=False, unique=True),
        sa.Column("external_id", sa.Text(), nullable=True),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(36, 18), nullable=False, server_default="0"),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("source_currency", sa.Text(), nullable=True),
        sa.Column("destination_currency", sa.Text(), nullable=True),
        sa.Column("rail", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="awaiting_funds"),
        sa.Column("fx_rate", sa.Numeric(24, 10), nullable=True),
        sa.Column("fee", sa.Numeric(36, 18), nullable=False, server_default="0"),
        sa.Column("app_fee", sa.Numeric(36, 18), nullable=False, server_default="0"),
        sa.Column("usd_equivalent", sa.Numeric(36, 18), nullable=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("counterparty", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.Text(), nullable=False, server_default=""),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("direction IN ('in', 'out')", name="transfers_direction_check"),
        sa.CheckConstraint("amount >= 0", name="transfers_amount_check"),
        sa.CheckConstraint("fee >= 0", name="transfers_fee_check"),
        sa.CheckConstraint("app_fee >= 0", name="transfers_app_fee_check"),
        sa.CheckConstraint(
            "usd_equivalent IS NULL OR usd_equivalent >= 0",
            name="transfers_usd_equivalent_check",
        ),
    )
    op.create_index("ix_transfers_wallet_id", "transfers", ["wallet_id"])
    op.create_index("ix_transfers_recipient_id", "transfers", ["recipient_id"])
    op.create_index("transfers_user_created_idx", "transfers", ["user_id", "created_at"])
    op.create_index(
        "transfers_user_external_id_uidx",
        "transfers",
        ["user_id", "external_id"],
        unique=True,
        sqlite_where=sa.text("external_id IS NOT NULL"),
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )
    op.create_index(
        "transfers_user_outbound_created_idx",
        "transfers",
        ["user_id", "created_at"],
        sqlite_where=sa.text("direction = 'out'"),
        postgresql_where=sa.text("direction = 'out'"),
    )


def downgrade() -> None:
    """Drop all 10 baseline tables and indexes in reverse dependency order."""
    op.drop_index("transfers_user_outbound_created_idx", table_name="transfers")
    op.drop_index("transfers_user_external_id_uidx", table_name="transfers")
    op.drop_index("transfers_user_created_idx", table_name="transfers")
    op.drop_index("ix_transfers_recipient_id", table_name="transfers")
    op.drop_index("ix_transfers_wallet_id", table_name="transfers")
    op.drop_table("transfers")

    op.drop_index("recipients_user_active_created_idx", table_name="recipients")
    op.drop_table("recipients")

    op.drop_index("virtual_accounts_user_created_idx", table_name="virtual_accounts")
    op.drop_index("ix_virtual_accounts_wallet_id", table_name="virtual_accounts")
    op.drop_table("virtual_accounts")

    op.drop_index("compliance_submissions_user_status_idx", table_name="compliance_submissions")
    op.drop_table("compliance_submissions")

    op.drop_index("information_requests_user_status_idx", table_name="information_requests")
    op.drop_table("information_requests")

    op.drop_index("ix_endorsements_user_id", table_name="endorsements")
    op.drop_table("endorsements")

    op.drop_index("wallets_one_primary_per_user_uidx", table_name="wallets")
    op.drop_index("wallets_one_vault_per_user_uidx", table_name="wallets")
    op.drop_index("wallets_user_created_idx", table_name="wallets")
    op.drop_table("wallets")

    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")

    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")

    op.drop_index("ix_profiles_canonical_email", table_name="profiles")
    op.drop_table("profiles")
