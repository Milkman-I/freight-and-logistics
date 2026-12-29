"""Add webhook_events table and event timestamp columns for newer-wins guards.

Revision ID: 0002_webhooks_event_ts
Revises: 0001_initial_schema
Create Date: 2026-12-29 00:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_webhooks_event_ts"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
_BIGINT_PK_TYPE = sa.BigInteger().with_variant(sa.Integer(), "sqlite")

_SOURCE_TS_TABLES: tuple[str, ...] = (
    "endorsements",
    "information_requests",
    "compliance_submissions",
    "virtual_accounts",
    "transfers",
)


def upgrade() -> None:
    """Create webhook_events table and add source/event timestamp columns."""
    op.add_column(
        "profiles", sa.Column("last_kyc_event_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "profiles", sa.Column("last_tos_event_at", sa.DateTime(timezone=True), nullable=True)
    )

    for table_name in _SOURCE_TS_TABLES:
        op.add_column(
            table_name,
            sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    op.create_table(
        "webhook_events",
        sa.Column("id", _BIGINT_PK_TYPE, sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("provider_event_id", sa.Text(), nullable=True, unique=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("payload", _JSON_TYPE, nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "processed", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("webhook_events_kind_created_idx", "webhook_events", ["kind", "created_at"])


def downgrade() -> None:
    """Drop webhook_events table and event timestamp columns."""
    op.drop_index("webhook_events_kind_created_idx", table_name="webhook_events")
    op.drop_table("webhook_events")

    for table_name in reversed(_SOURCE_TS_TABLES):
        op.drop_column(table_name, "source_updated_at")

    op.drop_column("profiles", "last_tos_event_at")
    op.drop_column("profiles", "last_kyc_event_at")
