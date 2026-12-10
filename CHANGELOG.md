# Changelog

All notable changes to the Freight & Logistics (`F&L`) platform are documented in this file.

## [Unreleased] — 2026-12-10

### Added
- **Database Repository Layer (`backend/app/db/`)**: Extracted inline Supabase PostgREST queries into per-domain modules: `profiles.py`, `wallets.py`, `compliance.py`, `virtual_accounts.py`, `recipients.py`, `transfers.py`, and `webhooks.py`.
- **Utilities Layer (`backend/app/utils/`)**: Extracted pure helpers into `money.py`, `price.py`, `jwt.py`, `datetime.py`, `validation.py`, and `due_mappers.py`.
- **Due Error Codes (`backend/app/core/due_errors.py`)**: Added `DueErrorCode` (`StrEnum`) covering documented Due Network API error codes and `is_due_conflict()` to replace raw `exc.message` string matching.
- **Auth Schema (`backend/app/schemas/auth.py`)**: Moved `CurrentUser` out of `backend/app/core/auth.py` into `app/schemas/`.
- **Database Migration (`supabase/migrations/20261210100000_transfers_numeric_amounts.sql`)**: Migrated `public.transfers` from `bigint` minor-unit columns (`amount_minor`, `fee_minor`, `app_fee_minor`, `usd_equivalent_minor`) to exact `numeric(36, 18)` columns (`amount`, `fee`, `app_fee`, `usd_equivalent`) and applied it to Supabase.
- **Due API Modular Docs (`docs/due-api/`)**: Added modular Due Network API reference playbooks and endpoint guides.

### Changed
- **Monetary Precision (Backend & Frontend)**: Replaced `*_minor` integer scaling across `backend/app/services/` (`transfers.py`, `webhooks.py`), `backend/app/utils/money.py`, `backend/app/utils/price.py`, `backend/tests/test_transfers.py`, and `frontend/src/` (`types/money.ts`, `utils/format.ts`, `services/money.ts`, `activity/page.tsx`, `History.tsx`, `Cashflow.tsx`) with direct `Decimal` / `numeric` values.
- **Quote Fee Placement (`backend/app/utils/price.py`)**: Simplified `build_quote_body()` to always attach `applicationFeeBps` and `applicationFeeAmount` to the `source` (sender) leg.
- **Channels Endpoint (`backend/app/routers/meta.py`, `backend/app/services/meta.py`)**: Removed backend channel enrichment/sorting and changed `only_available` default from `True` to `False` so `/api/meta/channels` returns all Due channels directly.
- **Code Ordering & Naming**:
  - Reordered `backend/app/clients/due.py` and service modules (`transfers.py`, `virtual_accounts.py`, `compliance.py`) into clear commented sections.
  - Standardized function names across `services/` (`get_user_fee`, `create_onboarding_account`, `create_vault_wallet`, `_check_*`, `_get_user_id_by_due_account`, `_handle_virtual_account_updated`), `utils/money.py` (`get_transfer_fee`, `parse_decimal`), and `db/` (`save_*`, `deactivate_*`).
  - Updated `backend/CODING_STYLE.md` to document `app/db/`, `app/utils/`, single-line `Field(...)` declarations, single-line `def` signatures for `<= 5` arguments, and multi-line `def` signatures for `> 5` arguments.

### Removed
- Removed `backend/app/utils/channels.py` and the obsolete channel enrichment/sorting test.
- Removed `STABLECOIN_CURRENCIES` from `backend/app/utils/money.py`.
- Removed unused `admin_emails` / `admin_email_set` / `ADMIN_EMAILS` from `backend/app/config.py` and `backend/.env.example`.
- Removed `macroOf`, `toMajor`, and `*_minor` fields from `frontend/src/utils/format.ts` and `frontend/src/types/money.ts`.
