-- Clean initial Supabase schema for F&L (Due Network backend + Supabase Auth/Postgres)
-- Follows Supabase & Postgres best practices: private trigger functions, explicit grants,
-- indexed foreign keys, lowercase snake_case identifiers, and cached (select auth.uid()) RLS.

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

-- 1. Trigger helper functions in private schema
create or replace function private.set_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create or replace function private.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, email, full_name)
  values (
    new.id,
    coalesce(new.email, ''),
    coalesce(new.raw_user_meta_data ->> 'full_name', '')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

revoke execute on function private.handle_new_user() from public, anon, authenticated;

create or replace function private.guard_profile_columns()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
  if current_user = 'authenticated' then
    if new.due_account_id is distinct from old.due_account_id
       or new.kyc_status is distinct from old.kyc_status
       or new.tos_status is distinct from old.tos_status
       or new.tos_token is distinct from old.tos_token
       or new.tos_link is distinct from old.tos_link
       or new.tos_accepted_at is distinct from old.tos_accepted_at
       or new.status is distinct from old.status then
      raise exception 'Server-managed profile columns cannot be modified directly.'
        using errcode = '42501';
    end if;
  end if;
  return new;
end;
$$;

-- 2. Tables
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  full_name text not null default '',
  account_type text check (account_type in ('individual', 'business')),
  country text check (country is null or char_length(country) = 2),
  category text,
  due_account_id text unique,
  kyc_status text not null default 'not_started'
    check (kyc_status in ('not_started', 'incomplete', 'under_review', 'approved', 'rejected')),
  tos_status text not null default 'pending'
    check (tos_status in ('pending', 'accepted')),
  tos_token text,
  tos_link text,
  tos_accepted_at timestamptz,
  status text not null default 'active'
    check (status in ('active', 'deactivated')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.wallets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  kind text not null check (kind in ('due_vault', 'external')),
  due_wallet_id text unique,
  due_vault_key_id text unique,
  address text not null,
  network_family text not null default 'evm' check (network_family in ('evm', 'starknet')),
  is_primary boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, address)
);

create index wallets_user_created_idx
  on public.wallets (user_id, created_at);
create unique index wallets_one_vault_per_user_uidx
  on public.wallets (user_id) where kind = 'due_vault';
create unique index wallets_one_primary_per_user_uidx
  on public.wallets (user_id) where is_primary;

create table public.endorsements (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  code text not null,
  status text not null default 'requested'
    check (status in ('requested', 'approved', 'rejected', 'revoked')),
  last_event_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, code)
);

create table public.information_requests (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  due_rfi_id text not null unique,
  kind text not null,
  preset_code text,
  subject_kind text,
  subject_id text,
  active_submission_id text,
  attempt_count integer not null default 1 check (attempt_count >= 1),
  status text not null default 'requested',
  last_event_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index information_requests_user_status_idx
  on public.information_requests (user_id, status);

create table public.compliance_submissions (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.profiles(id) on delete cascade,
  due_submission_id text not null unique,
  due_rfi_id text,
  preset_code text,
  subject_kind text,
  is_video_id boolean not null default false,
  status text not null default 'open'
    check (status in ('open', 'processing', 'completed')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index compliance_submissions_user_status_idx
  on public.compliance_submissions (user_id, status);

create table public.virtual_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  wallet_id uuid references public.wallets(id) on delete set null,
  due_va_id text unique,
  due_va_key text not null unique,
  schema_in text not null,
  currency_in text not null,
  rail_out text not null,
  currency_out text not null,
  reference text,
  routing_number text,
  account_number text,
  iban text,
  bank_name text,
  beneficiary_name text,
  details jsonb,
  is_named boolean not null default false,
  status text not null default 'pending'
    check (status in ('pending', 'active', 'failed')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index virtual_accounts_user_created_idx
  on public.virtual_accounts (user_id, created_at);
create index virtual_accounts_wallet_id_idx
  on public.virtual_accounts (wallet_id);

create table public.recipients (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  due_recipient_id text not null unique,
  label text not null default '',
  schema text not null default '',
  is_external boolean not null default true,
  is_active boolean not null default true,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index recipients_user_active_created_idx
  on public.recipients (user_id, is_active, created_at desc);

create table public.transfers (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  wallet_id uuid references public.wallets(id) on delete set null,
  recipient_id uuid references public.recipients(id) on delete set null,
  due_transfer_id text not null unique,
  external_id text,
  direction text not null check (direction in ('in', 'out')),
  amount_minor bigint not null check (amount_minor >= 0),
  currency text not null,
  source_currency text,
  destination_currency text,
  rail text,
  status text not null default 'awaiting_funds',
  fx_rate numeric(24, 10),
  fee_minor bigint not null default 0 check (fee_minor >= 0),
  app_fee_minor bigint not null default 0 check (app_fee_minor >= 0),
  usd_equivalent_minor bigint check (usd_equivalent_minor is null or usd_equivalent_minor >= 0),
  description text not null default '',
  counterparty text not null default '',
  category text not null default '',
  expires_at timestamptz,
  last_event_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index transfers_user_created_idx
  on public.transfers (user_id, created_at desc);
create unique index transfers_user_external_id_uidx
  on public.transfers (user_id, external_id) where external_id is not null;
create index transfers_user_outbound_created_idx
  on public.transfers (user_id, created_at desc) where direction = 'out';
create index transfers_wallet_id_idx
  on public.transfers (wallet_id);
create index transfers_recipient_id_idx
  on public.transfers (recipient_id);

create table public.webhook_events (
  id bigint generated always as identity primary key,
  provider_event_id text unique,
  kind text not null,
  payload jsonb not null default '{}'::jsonb,
  occurred_at timestamptz,
  attempted_at timestamptz,
  processed boolean not null default false,
  processing_error text,
  created_at timestamptz not null default now()
);

-- 3. Triggers
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function private.handle_new_user();

create trigger guard_profile_columns_trg
  before update on public.profiles
  for each row execute function private.guard_profile_columns();

create trigger profiles_set_updated_at
  before update on public.profiles
  for each row execute function private.set_updated_at();

create trigger wallets_set_updated_at
  before update on public.wallets
  for each row execute function private.set_updated_at();

create trigger endorsements_set_updated_at
  before update on public.endorsements
  for each row execute function private.set_updated_at();

create trigger information_requests_set_updated_at
  before update on public.information_requests
  for each row execute function private.set_updated_at();

create trigger compliance_submissions_set_updated_at
  before update on public.compliance_submissions
  for each row execute function private.set_updated_at();

create trigger virtual_accounts_set_updated_at
  before update on public.virtual_accounts
  for each row execute function private.set_updated_at();

create trigger recipients_set_updated_at
  before update on public.recipients
  for each row execute function private.set_updated_at();

create trigger transfers_set_updated_at
  before update on public.transfers
  for each row execute function private.set_updated_at();

-- 4. Row-Level Security & Least-Privilege Grants
alter table public.profiles enable row level security;
alter table public.wallets enable row level security;
alter table public.endorsements enable row level security;
alter table public.information_requests enable row level security;
alter table public.compliance_submissions enable row level security;
alter table public.virtual_accounts enable row level security;
alter table public.recipients enable row level security;
alter table public.transfers enable row level security;
alter table public.webhook_events enable row level security;

revoke all on
  public.profiles,
  public.wallets,
  public.endorsements,
  public.information_requests,
  public.compliance_submissions,
  public.virtual_accounts,
  public.recipients,
  public.transfers,
  public.webhook_events
from anon;

revoke all on public.webhook_events from authenticated;

revoke insert, update, delete on
  public.wallets,
  public.endorsements,
  public.information_requests,
  public.compliance_submissions,
  public.virtual_accounts,
  public.recipients,
  public.transfers
from authenticated;

grant select on
  public.wallets,
  public.endorsements,
  public.information_requests,
  public.compliance_submissions,
  public.virtual_accounts,
  public.recipients,
  public.transfers
to authenticated;

revoke insert, delete, update on public.profiles from authenticated;
grant select, update (full_name, account_type, country, category)
  on public.profiles to authenticated;

create policy profiles_select_own
  on public.profiles for select
  to authenticated
  using ((select auth.uid()) = id);

create policy profiles_update_own
  on public.profiles for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);

create policy wallets_select_own
  on public.wallets for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy endorsements_select_own
  on public.endorsements for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy information_requests_select_own
  on public.information_requests for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy compliance_submissions_select_own
  on public.compliance_submissions for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy virtual_accounts_select_own
  on public.virtual_accounts for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy recipients_select_own
  on public.recipients for select
  to authenticated
  using ((select auth.uid()) = user_id);

create policy transfers_select_own
  on public.transfers for select
  to authenticated
  using ((select auth.uid()) = user_id);
