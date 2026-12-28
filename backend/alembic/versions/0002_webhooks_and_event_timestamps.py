"""Add webhook_events table and source_updated_at / event timestamp columns."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_webhooks_and_event_timestamps"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create webhook_events table and add newer-wins event timestamp columns."""
    op.create_table(
        "webhook_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("provider_event_id", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "payload",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("processed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_event_id"),
    )

    op.add_column(
        "profiles", sa.Column("last_kyc_event_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "profiles", sa.Column("last_tos_event_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "endorsements", sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "information_requests",
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "compliance_submissions",
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "virtual_accounts",
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "transfers", sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Drop webhook_events table and remove event timestamp columns."""
    op.drop_column("transfers", "source_updated_at")
    op.drop_column("virtual_accounts", "source_updated_at")
    op.drop_column("compliance_submissions", "source_updated_at")
    op.drop_column("information_requests", "source_updated_at")
    op.drop_column("endorsements", "source_updated_at")
    op.drop_column("profiles", "last_tos_event_at")
    op.drop_column("profiles", "last_kyc_event_at")
    op.drop_table("webhook_events")
