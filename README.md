# F&L — Web (Vite + React)

Stablecoin banking platform (receive-only): email sign-in → KYC → bank accounts → deposits. Deposits sweep straight to the user's own Base wallet.

## Stack

- **Vite + React 19 + TypeScript** (SPA) in `frontend/`
- **Tailwind v4** via `@tailwindcss/vite`
- **Design system**: [frontend/DESIGN-SYSTEM.md](frontend/DESIGN-SYSTEM.md) ("Lime Voltage") — tokens live in `frontend/src/tokens.css`
- **Supabase**: Auth (email + password) + Postgres (user, account, and transaction store)
  - Project: `nkpoijxwcowyrzcmvwjw` (eu-west-2)

## Run

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # type-checks + production build
```

`frontend/.env` (never commit; the publishable key is public info):

```
VITE_SUPABASE_URL=https://nkpoijxwcowyrzcmvwjw.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
```

## Structure

Routes live in `frontend/src/app`, pages in `frontend/src/features` (one folder per route):

```
frontend/src/
├── app/
│   └── App.tsx                  # BrowserRouter, session state (Supabase getSession + onAuthStateChange)
├── features/
│   ├── landing/                 # "/" marketing page (+ IsoShapes)
│   ├── auth/                    # "/login", "/signup" — dual mode, public-only guard
│   ├── kyc/                     # "/kyc" verification & account setup status (+ KycSteps)
│   ├── dashboard/               # "/app" real-data shell (+ AccountDetails, Cashflow, History, KycStrip, StatCard)
│   └── legal/                   # "/terms", "/privacy"
├── services/                    # all Supabase I/O lives here
│   ├── supabase.ts              # browser client (persistSession, detectSessionInUrl)
│   ├── profiles.ts              # user_profiles reads
│   └── money.ts                 # money_accounts + transactions + balances reads (fetchDashboardMoney)
├── types/                       # DB mirror types (user.ts: profile/KYC, money.ts: accounts/tx lifecycle)
├── utils/                       # format.ts (minor/major money), accounts.ts (naming, rails)
├── constants/                   # site.ts (landing copy), legal.ts (Terms/Privacy text)
├── components/                  # AppRail (signed-in nav), Logo, Footer, icons, ui.tsx primitives
├── tokens.css                   # F&L tokens (light + dark)
└── index.css                    # Tailwind v4 theme mapping of tokens
```

### Supabase database

Supabase is used strictly for **Auth** and **Postgres** (no Edge Functions). External payments-provider orchestration and webhooks are being moved to a dedicated backend service.

Database (canonical migrations in `supabase/migrations/*` — single source of truth; never hand-apply via dashboard):

| Migration | What it does |
|---|---|
| `20261022093423_create_user_profiles.sql` | `user_profiles` + `on_auth_user_created` trigger (`handle_new_user`) |
| `20261022093446_create_money_tables.sql` | `money_accounts`, `transactions` |
| `20261022093512_harden_rls_and_indexes.sql` | RLS policies, indexes, `guard_user_profile` trigger |
| `20261026071717_webhook_events_and_transfer_link.sql` | `webhook_events` audit table + unique transfer link index |
| `20261027093000_add_kyc_link.sql` | Legacy KYC link column (later dropped) |
| `20261027100000_money_accounts_new_bridge.sql` | `money_accounts.bank_name` / `beneficiary_name` / `wallet_address` |
| `20261027103000_bridge_config.sql` | Legacy provider config table (later dropped) |
| `20261027110000_transactions_rail_new_bridge.sql` | `transactions.rail` constraint update |
| `20261027140000_deposit_destination.sql` | `user_profiles.deposit_destination` (required sweep wallet — the user's own Base address, `^0x[a-fA-F0-9]{40}$` CHECK) + canonical `balances` view (`security_invoker`, excludes `external_sweep` rows) |
| `20261027150000_receive_only_transactions.sql` | drops `transactions_insert_own_out` — clients never insert transactions (receive-only; service role is the sole writer) |
| `20261027160000_remove_invoices.sql` | drops the retired invoices feature entirely (table, sequence, KYC-gate trigger + function) |
| `20261027170000_deep_cleanup.sql` | drops dead `transactions.account_id` (+index/FK); renames `user_profiles.google_email → email` (+ trigger functions rebuilt); locks config table to service role |
| `20261027180000_constrain_receive_only.sql` | tightens check constraints to receive-only domains — `money_accounts.kind` (`us_checking | eur_iban`), `money_accounts.currency` / `transactions.currency` (`USD | EUR`), and `transactions.rail` (`ach_push | fednow | wire | sepa | base`) |
| `20261029190000_mirror_upsert_unique_index.sql` | unique index on `money_accounts` external account id (later dropped) |
| `20261204061500_remove_bridge.sql` | drops all legacy provider columns/indexes/config table and rebuilds `guard_profile_columns()` for `kyc_status` + `email` only |

- **`user_profiles`** — `id` (= `auth.users`), `email`, `full_name`, `avatar_url`, `kyc_status` (`not_started | under_review | incomplete | approved | rejected`), `deposit_destination` (the user's own Base address that virtual-account deposits sweep into). The `guard_user_profile` trigger blocks non-service updates to `kyc_status` and `email`.
- **`money_accounts`** — `kind` (`us_checking | eur_iban`), `currency` (`USD | EUR`), `routing_number` / `account_number` / `iban`, `bank_name` / `beneficiary_name`, `wallet_address` (sweep destination), `rails` (`text[]`), `status` (`pending | active | failed`).
- **`transactions`** — `amount_minor > 0`, `currency` (`USD | EUR`), `rail` (`ach_push | fednow | wire | sepa | base`), `status` lifecycle (`awaiting_funds → funds_arriving → pending → funds_received → settled | failed`), `category`.

RLS: users can SELECT their own rows; `user_profiles` allows UPDATE own (column guard trigger); `transactions` and `money_accounts` are read-only for clients — the backend (service role) is the sole writer.

## What's needed for email sign-in to work

Supabase Auth → Providers: none — email + password is enabled by default. If you want instant sessions on signup (skip the confirmation email), turn off **Auth → Providers → Email → Confirm email**. With it on, users confirm then sign in; the form handles both paths.
