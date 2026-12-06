-- Align endorsement and virtual account status constraints with Due API lifecycle states,
-- lock down public.rls_auto_enable() execution, and prevent authenticated profile drift after onboarding.

alter table public.endorsements
  drop constraint if exists endorsements_status_check;

alter table public.endorsements
  add constraint endorsements_status_check
  check (status in (
    'requested',
    'processing',
    'awaiting_approval',
    'approved',
    'processing_error',
    'rejected',
    'revoked'
  ));

alter table public.virtual_accounts
  drop constraint if exists virtual_accounts_status_check;

alter table public.virtual_accounts
  add constraint virtual_accounts_status_check
  check (status in ('pending', 'active', 'failed', 'deactivated'));

revoke execute on function public.rls_auto_enable() from public, anon, authenticated;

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
