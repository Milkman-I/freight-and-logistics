"""One-shot transactional migration from Supabase Postgres public.* into native PostgreSQL."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.core.enums import KycStatus, TosStatus, UserStatus, WalletKind
from app.db.models import Base
from app.db.session import create_engine_from_url
from app.utils.validation import canonicalize_email

_TABLE_ORDER: tuple[str, ...] = (
    "profiles",
    "wallets",
    "endorsements",
    "information_requests",
    "compliance_submissions",
    "virtual_accounts",
    "recipients",
    "transfers",
)

_SEQUENCE_TABLES: tuple[str, ...] = (
    "endorsements",
    "information_requests",
    "compliance_submissions",
)

_SOURCE_COLUMNS: dict[str, tuple[str, ...]] = {
    "profiles": (
        "id",
        "email",
        "full_name",
        "account_type",
        "country",
        "category",
        "due_account_id",
        "kyc_status",
        "tos_status",
        "tos_token",
        "tos_link",
        "tos_accepted_at",
        "status",
        "app_fee_bps",
        "created_at",
        "updated_at",
    ),
    "wallets": (
        "id",
        "user_id",
        "kind",
        "due_wallet_id",
        "address",
        "network_family",
        "is_primary",
        "created_at",
        "updated_at",
    ),
    "endorsements": (
        "id",
        "user_id",
        "code",
        "status",
        "created_at",
        "updated_at",
    ),
    "information_requests": (
        "id",
        "user_id",
        "due_rfi_id",
        "kind",
        "preset_code",
        "subject_kind",
        "subject_id",
        "active_submission_id",
        "attempt_count",
        "status",
        "created_at",
        "updated_at",
    ),
    "compliance_submissions": (
        "id",
        "user_id",
        "due_submission_id",
        "due_rfi_id",
        "preset_code",
        "subject_kind",
        "is_video_id",
        "status",
        "created_at",
        "updated_at",
    ),
    "virtual_accounts": (
        "id",
        "user_id",
        "wallet_id",
        "due_va_id",
        "due_va_key",
        "schema_in",
        "currency_in",
        "rail_out",
        "currency_out",
        "reference",
        "routing_number",
        "account_number",
        "iban",
        "bank_name",
        "beneficiary_name",
        "details",
        "is_named",
        "status",
        "created_at",
        "updated_at",
    ),
    "recipients": (
        "id",
        "user_id",
        "due_recipient_id",
        "label",
        "schema",
        "is_external",
        "is_active",
        "details",
        "created_at",
        "updated_at",
    ),
    "transfers": (
        "id",
        "user_id",
        "wallet_id",
        "recipient_id",
        "due_transfer_id",
        "external_id",
        "direction",
        "amount",
        "currency",
        "source_currency",
        "destination_currency",
        "rail",
        "status",
        "fx_rate",
        "fee",
        "app_fee",
        "usd_equivalent",
        "description",
        "counterparty",
        "category",
        "expires_at",
        "created_at",
        "updated_at",
    ),
}

_UUID_COLUMNS: frozenset[str] = frozenset({"user_id", "wallet_id", "recipient_id"})
_UUID_PK_TABLES: frozenset[str] = frozenset(
    {"profiles", "wallets", "virtual_accounts", "recipients", "transfers"}
)
_DATETIME_COLUMNS: frozenset[str] = frozenset(
    {"tos_accepted_at", "expires_at", "created_at", "updated_at"}
)
_DECIMAL_COLUMNS: frozenset[str] = frozenset(
    {"amount", "fx_rate", "fee", "app_fee", "usd_equivalent"}
)
_BOOL_COLUMNS: frozenset[str] = frozenset(
    {"is_primary", "is_video_id", "is_named", "is_external", "is_active"}
)
_BATCH_SIZE = 500


def _to_async_url(url: str) -> str:
    """Normalize PostgreSQL URLs to asyncpg (mapping sslmode->ssl) while preserving SQLite URLs."""
    cleaned = url.strip()
    if not cleaned:
        raise ValueError("Database URL must not be empty.")
    if cleaned.startswith("sqlite+aiosqlite://"):
        return cleaned
    if cleaned.startswith("sqlite://"):
        return "sqlite+aiosqlite://" + cleaned.removeprefix("sqlite://")

    if cleaned.startswith("postgresql://"):
        normalized = "postgresql+asyncpg://" + cleaned.removeprefix("postgresql://")
    elif cleaned.startswith("postgres://"):
        normalized = "postgresql+asyncpg://" + cleaned.removeprefix("postgres://")
    else:
        normalized = cleaned

    if normalized.startswith("postgresql+asyncpg://"):
        parsed = urlsplit(normalized)
        if parsed.query:
            params = parse_qsl(parsed.query, keep_blank_values=True)
            has_ssl = any(key == "ssl" for key, _ in params)
            translated: list[tuple[str, str]] = []
            for key, value in params:
                if key == "sslmode":
                    if not has_ssl:
                        translated.append(("ssl", value))
                        has_ssl = True
                else:
                    translated.append((key, value))
            normalized = urlunsplit(parsed._replace(query=urlencode(translated)))
    return normalized


def _coerce_uuid(value: Any) -> UUID | None:
    if value is None:
        return None
    if isinstance(value, UUID):
        return value
    return UUID(str(value))


def _coerce_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    raw = str(value).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _coerce_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _coerce_json(value: Any, *, default_empty_dict: bool = False) -> dict[str, Any] | None:
    if value is None:
        return {} if default_empty_dict else None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            return parsed
        raise ValueError(f"Expected JSON object in details column, got {type(parsed).__name__}.")
    raise ValueError(f"Unsupported JSON value type: {type(value).__name__}.")


def _qualified_source_table(conn: AsyncConnection, table_name: str) -> str:
    return f"public.{table_name}" if conn.dialect.name == "postgresql" else table_name


async def _fetch_source_rows(conn: AsyncConnection, table_name: str) -> list[dict[str, Any]]:
    columns = _SOURCE_COLUMNS[table_name]
    col_sql = ", ".join(columns)
    qualified = _qualified_source_table(conn, table_name)
    result = await conn.execute(text(f"SELECT {col_sql} FROM {qualified}"))
    return [dict(row) for row in result.mappings().all()]


def _transform_row(table_name: str, raw: dict[str, Any]) -> dict[str, Any]:
    row = dict(raw)

    if table_name in _UUID_PK_TABLES:
        row["id"] = _coerce_uuid(row["id"])
    else:
        row["id"] = int(row["id"])

    for col in _UUID_COLUMNS:
        if col in row:
            row[col] = _coerce_uuid(row[col])

    for col in _DATETIME_COLUMNS:
        if col in row:
            row[col] = _coerce_datetime(row[col])

    for col in _DECIMAL_COLUMNS:
        if col in row:
            row[col] = _coerce_decimal(row[col])

    for col in _BOOL_COLUMNS:
        if col in row:
            row[col] = bool(row[col])

    if "details" in row:
        row["details"] = _coerce_json(
            row["details"],
            default_empty_dict=(table_name == "recipients"),
        )

    if table_name == "profiles":
        email = str(row["email"])
        row["email"] = email
        row["canonical_email"] = canonicalize_email(email)
        # Force every migrated Supabase user to set a fresh password before login.
        row["password_hash"] = None
        row["must_reset_password"] = True
        row["full_name"] = "" if row["full_name"] is None else str(row["full_name"])
        row["kyc_status"] = row["kyc_status"] or KycStatus.NOT_STARTED.value
        row["tos_status"] = row["tos_status"] or TosStatus.PENDING.value
        row["status"] = row["status"] or UserStatus.ACTIVE.value
        row["app_fee_bps"] = 250 if row["app_fee_bps"] is None else int(row["app_fee_bps"])
    elif table_name == "information_requests":
        row["attempt_count"] = 1 if row["attempt_count"] is None else int(row["attempt_count"])
    elif table_name == "transfers":
        row["amount"] = Decimal("0") if row["amount"] is None else row["amount"]
        row["fee"] = Decimal("0") if row["fee"] is None else row["fee"]
        row["app_fee"] = Decimal("0") if row["app_fee"] is None else row["app_fee"]
        row["description"] = "" if row["description"] is None else str(row["description"])
        row["counterparty"] = "" if row["counterparty"] is None else str(row["counterparty"])
        row["category"] = "" if row["category"] is None else str(row["category"])

    return row


def _validate_unique_canonical_emails(profiles: list[dict[str, Any]]) -> None:
    seen: set[str] = set()
    duplicates: list[str] = []
    for row in profiles:
        canonical = str(row["canonical_email"])
        if canonical in seen:
            duplicates.append(canonical)
        seen.add(canonical)
    if duplicates:
        joined = ", ".join(sorted(set(duplicates)))
        raise ValueError(f"Duplicate canonical_email in source profiles: {joined}")


async def _count_target_table(conn: AsyncConnection, table_name: str) -> int:
    table = Base.metadata.tables[table_name]
    result = await conn.execute(select(func.count()).select_from(table))
    return int(result.scalar_one())


async def _insert_rows(
    conn: AsyncConnection,
    table_name: str,
    rows: list[dict[str, Any]],
) -> None:
    if not rows:
        return
    table = Base.metadata.tables[table_name]
    stmt = (
        pg_insert(table).on_conflict_do_nothing()
        if conn.dialect.name == "postgresql"
        else sqlite_insert(table).on_conflict_do_nothing()
    )
    for start in range(0, len(rows), _BATCH_SIZE):
        await conn.execute(stmt, rows[start : start + _BATCH_SIZE])


async def _reset_postgres_sequences(conn: AsyncConnection) -> None:
    if conn.dialect.name != "postgresql":
        return
    for seq_table in _SEQUENCE_TABLES:
        await conn.execute(
            text(
                f"SELECT setval("
                f"pg_get_serial_sequence('public.{seq_table}', 'id'), "
                f"COALESCE(MAX(id), 1), "
                f"MAX(id) IS NOT NULL"
                f") FROM public.{seq_table}"
            )
        )


async def migrate_database(
    source_url: str,
    target_url: str,
    *,
    dry_run: bool = False,
    engine_factory: Callable[[str], AsyncEngine] = create_engine_from_url,
) -> dict[str, int]:
    """Copy all 8 domain tables from Supabase Postgres into native PostgreSQL in one transaction."""
    async_source = _to_async_url(source_url)
    async_target = _to_async_url(target_url) if (not dry_run or target_url.strip()) else ""

    source_engine = engine_factory(async_source)
    target_engine = None if dry_run else engine_factory(async_target)
    try:
        transformed: dict[str, list[dict[str, Any]]] = {}
        async with source_engine.connect() as source_conn:
            for table_name in _TABLE_ORDER:
                raw_rows = await _fetch_source_rows(source_conn, table_name)
                transformed[table_name] = [_transform_row(table_name, row) for row in raw_rows]

        # Skip deprecated due_vault wallets and nullify dangling wallet_id references.
        skipped_wallet_ids = {
            row["id"] for row in transformed["wallets"] if row.get("kind") != WalletKind.EXTERNAL
        }
        if skipped_wallet_ids:
            transformed["wallets"] = [
                row for row in transformed["wallets"] if row["id"] not in skipped_wallet_ids
            ]
            for table_name in ("virtual_accounts", "transfers"):
                for row in transformed[table_name]:
                    if row.get("wallet_id") in skipped_wallet_ids:
                        row["wallet_id"] = None

        _validate_unique_canonical_emails(transformed["profiles"])
        counts = {table_name: len(transformed[table_name]) for table_name in _TABLE_ORDER}

        if dry_run:
            return counts

        assert target_engine is not None
        async with target_engine.begin() as target_conn:
            initial_counts = {
                table_name: await _count_target_table(target_conn, table_name)
                for table_name in _TABLE_ORDER
            }

            for table_name in _TABLE_ORDER:
                await _insert_rows(target_conn, table_name, transformed[table_name])

            await _reset_postgres_sequences(target_conn)

            for table_name in _TABLE_ORDER:
                source_count = counts[table_name]
                target_count = await _count_target_table(target_conn, table_name)
                if target_count < source_count or (
                    initial_counts[table_name] == 0 and target_count != source_count
                ):
                    raise RuntimeError(
                        f"Post-copy row-count verification failed for '{table_name}': "
                        f"source={source_count}, target={target_count}, "
                        f"initial={initial_counts[table_name]}."
                    )

        return counts
    finally:
        await source_engine.dispose()
        if target_engine is not None:
            await target_engine.dispose()


def main() -> None:
    """CLI entrypoint for migrating data from Supabase Postgres to native PostgreSQL."""
    parser = argparse.ArgumentParser(
        description="Migrate F&L public.* tables from Supabase Postgres to native PostgreSQL.",
    )
    parser.add_argument(
        "--source-url",
        default=os.environ.get("SUPABASE_DB_URL", ""),
        help="Source Supabase Postgres URL (defaults to SUPABASE_DB_URL).",
    )
    parser.add_argument(
        "--target-url",
        default=os.environ.get("DATABASE_URL", ""),
        help="Target native PostgreSQL URL (defaults to DATABASE_URL).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate source rows and print table counts without writing to target.",
    )
    args = parser.parse_args()

    if not args.source_url.strip():
        print("ERROR: --source-url or SUPABASE_DB_URL is required.", file=sys.stderr)
        sys.exit(1)
    if not args.dry_run and not args.target_url.strip():
        print("ERROR: --target-url or DATABASE_URL is required.", file=sys.stderr)
        sys.exit(1)

    counts = asyncio.run(
        migrate_database(args.source_url, args.target_url, dry_run=args.dry_run),
    )
    mode = "DRY RUN" if args.dry_run else "MIGRATED"
    print(f"[{mode}] Row counts by table:")
    for table_name, count in counts.items():
        print(f"  {table_name}: {count}")


if __name__ == "__main__":
    main()
