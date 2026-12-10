-- Add dedicated webhook event timestamps on public.profiles so unrelated profile edits
-- do not cause KYC/ToS webhooks to be treated as stale, and restore post-onboarding column locks.

alter table public.profiles
  add column if not exists last_kyc_event_at timestamptz,
  add column if not exists last_tos_event_at timestamptz;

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
       or new.app_fee_amount is distinct from old.app_fee_amount
       or new.last_kyc_event_at is distinct from old.last_kyc_event_at
       or new.last_tos_event_at is distinct from old.last_tos_event_at then
      raise exception 'Server-managed profile columns cannot be modified directly.'
        using errcode = '42501';
    end if;

    if old.due_account_id is not null and (
      new.account_type is distinct from old.account_type
      or new.country is distinct from old.country
      or new.category is distinct from old.category
    ) then
      raise exception 'Onboarding profile fields cannot be modified after Due account creation.'
        using errcode = '42501';
    end if;
  end if;
  return new;
end;
$$;
