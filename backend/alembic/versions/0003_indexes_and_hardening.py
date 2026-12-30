"""Add missing performance/retention indexes and drop redundant endorsement index.

Revision ID: 0003_indexes_and_hardening
Revises: 0002_webhooks_event_ts
Create Date: 2026-12-30 00:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_indexes_and_hardening"
down_revision: str | None = "0002_webhooks_event_ts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create missing query/retention indexes and drop redundant ix_endorsements_user_id."""
    op.create_index("ix_profiles_created_at", "profiles", ["created_at"])
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])
    op.create_index("ix_password_reset_tokens_expires_at", "password_reset_tokens", ["expires_at"])
    op.create_index(
        "transfers_awaiting_expiry_idx",
        "transfers",
        ["expires_at", "created_at"],
        postgresql_where=sa.text("status = 'awaiting_funds'"),
    )
    op.create_index(
        "webhook_events_unprocessed_idx",
        "webhook_events",
        ["created_at"],
        postgresql_where=sa.text("processed IS FALSE"),
    )
    op.drop_index("ix_endorsements_user_id", table_name="endorsements")


def downgrade() -> None:
    """Revert index changes."""
    op.create_index("ix_endorsements_user_id", "endorsements", ["user_id"])
    op.drop_index("webhook_events_unprocessed_idx", table_name="webhook_events")
    op.drop_index("transfers_awaiting_expiry_idx", table_name="transfers")
    op.drop_index("ix_password_reset_tokens_expires_at", table_name="password_reset_tokens")
    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_profiles_created_at", table_name="profiles")
