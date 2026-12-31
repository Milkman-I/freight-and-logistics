"""Move primary wallet pointer to profiles.primary_wallet_id for lock-free updates.

Revision ID: 0004_lock_free_primary_wallet
Revises: 0003_indexes_and_hardening
Create Date: 2026-12-30 00:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_lock_free_primary_wallet"
down_revision: str | None = "0003_indexes_and_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add profiles.primary_wallet_id, backfill from wallets.is_primary, and drop old column."""
    op.add_column("profiles", sa.Column("primary_wallet_id", sa.Uuid(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_profiles_primary_wallet_id",
        "profiles",
        "wallets",
        ["primary_wallet_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_profiles_primary_wallet_id",
        "profiles",
        ["primary_wallet_id"],
        postgresql_where=sa.text("primary_wallet_id IS NOT NULL"),
    )
    op.execute(
        """
        UPDATE profiles AS p
        SET primary_wallet_id = w.id
        FROM wallets AS w
        WHERE w.user_id = p.id AND w.is_primary IS TRUE
        """
    )
    op.drop_index("wallets_one_primary_per_user_uidx", table_name="wallets")
    op.drop_column("wallets", "is_primary")


def downgrade() -> None:
    """Restore wallets.is_primary and partial unique index from profiles.primary_wallet_id."""
    op.add_column(
        "wallets",
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        """
        UPDATE wallets AS w
        SET is_primary = TRUE
        FROM profiles AS p
        WHERE p.id = w.user_id AND p.primary_wallet_id = w.id
        """
    )
    op.create_index(
        "wallets_one_primary_per_user_uidx",
        "wallets",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_primary IS TRUE"),
    )
    op.drop_index("ix_profiles_primary_wallet_id", table_name="profiles")
    op.drop_constraint("fk_profiles_primary_wallet_id", "profiles", type_="foreignkey")
    op.drop_column("profiles", "primary_wallet_id")
