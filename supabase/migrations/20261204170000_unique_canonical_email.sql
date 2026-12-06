-- Enforce one account per canonical email address (normalizes Gmail dots, +tags, and googlemail.com).

create or replace function private.canonical_email(raw_email text)
returns text
language plpgsql
immutable
strict
set search_path = ''
as $$
declare
  cleaned text := lower(btrim(raw_email));
  at_pos integer := position('@' in cleaned);
  local_part text;
  domain_part text;
begin
  if at_pos = 0 then
    return cleaned;
  end if;

  local_part := substring(cleaned from 1 for at_pos - 1);
  domain_part := substring(cleaned from at_pos + 1);

  if domain_part in ('gmail.com', 'googlemail.com') then
    local_part := replace(split_part(local_part, '+', 1), '.', '');
    domain_part := 'gmail.com';
  end if;

  return local_part || '@' || domain_part;
end;
$$;

revoke execute on function private.canonical_email(text) from public, anon, authenticated;

create unique index if not exists profiles_canonical_email_key
  on public.profiles (private.canonical_email(email))
  where email <> '';
