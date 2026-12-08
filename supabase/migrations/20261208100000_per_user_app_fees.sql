-- Per-user developer/application fee overrides on public.profiles
-- Null values fall back to backend DEFAULT_APP_FEE_BPS / DEFAULT_APP_FEE_AMOUNT.

alter table public.profiles
  add column if not exists app_fee_bps integer
    check (app_fee_bps is null or (app_fee_bps >= -1000 and app_fee_bps <= 10000)),
  add column if not exists app_fee_amount numeric(18, 6)
    check (app_fee_amount is null or app_fee_amount >= 0);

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
       or new.status is distinct from old.status
       or new.app_fee_bps is distinct from old.app_fee_bps
       or new.app_fee_amount is distinct from old.app_fee_amount then
      raise exception 'Server-managed profile columns cannot be modified directly.'
        using errcode = '42501';
    end if;
  end if;
  return new;
end;
$$;
