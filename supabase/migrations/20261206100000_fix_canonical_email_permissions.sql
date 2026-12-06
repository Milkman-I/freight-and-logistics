-- Allow Postgres index evaluation of private.canonical_email(email) during INSERT/UPDATE on public.profiles.

grant usage on schema private to service_role, authenticated;
grant execute on function private.canonical_email(text) to service_role, authenticated;
