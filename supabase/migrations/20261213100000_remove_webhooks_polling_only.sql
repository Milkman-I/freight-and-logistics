-- Remove webhook-only table and event timestamp columns now that state sync uses polling only.

alter table public.profiles
  drop column if exists last_kyc_event_at,
  drop column if exists last_tos_event_at;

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

alter table public.endorsements drop column if exists last_event_at;
alter table public.information_requests drop column if exists last_event_at;
alter table public.transfers drop column if exists last_event_at;

drop table if exists public.webhook_events;
