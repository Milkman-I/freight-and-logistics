-- Make per-user fee columns NOT NULL with 250 bps (2.5%) and 0 flat fee defaults.

update public.profiles
set
  app_fee_bps = coalesce(app_fee_bps, 250),
  app_fee_amount = coalesce(app_fee_amount, 0)
where app_fee_bps is null or app_fee_amount is null;

alter table public.profiles
  alter column app_fee_bps set default 250,
  alter column app_fee_bps set not null,
  alter column app_fee_amount set default 0,
  alter column app_fee_amount set not null;
