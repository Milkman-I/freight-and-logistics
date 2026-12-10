-- Migrate public.transfers monetary columns from bigint *_minor units to exact numeric(36, 18) decimal amounts.

alter table public.transfers
  add column amount numeric(36, 18) not null default 0 check (amount >= 0),
  add column fee numeric(36, 18) not null default 0 check (fee >= 0),
  add column app_fee numeric(36, 18) not null default 0 check (app_fee >= 0),
  add column usd_equivalent numeric(36, 18) check (usd_equivalent is null or usd_equivalent >= 0);

update public.transfers
set
  amount = amount_minor::numeric / power(
    10::numeric,
    case
      when upper(currency) = 'ETH' then 18
      when upper(currency) in ('USDC', 'EURC', 'USDT', 'BRLA') then 6
      when upper(currency) in ('BIF', 'CLP', 'GNF', 'JPY', 'KRW', 'PYG', 'RWF', 'TZS', 'UGX', 'VND', 'XAF', 'XOF', 'XPF') then 0
      else 2
    end
  ),
  fee = fee_minor::numeric / power(
    10::numeric,
    case
      when upper(currency) = 'ETH' then 18
      when upper(currency) in ('USDC', 'EURC', 'USDT', 'BRLA') then 6
      when upper(currency) in ('BIF', 'CLP', 'GNF', 'JPY', 'KRW', 'PYG', 'RWF', 'TZS', 'UGX', 'VND', 'XAF', 'XOF', 'XPF') then 0
      else 2
    end
  ),
  app_fee = app_fee_minor::numeric / power(
    10::numeric,
    case
      when upper(currency) = 'ETH' then 18
      when upper(currency) in ('USDC', 'EURC', 'USDT', 'BRLA') then 6
      when upper(currency) in ('BIF', 'CLP', 'GNF', 'JPY', 'KRW', 'PYG', 'RWF', 'TZS', 'UGX', 'VND', 'XAF', 'XOF', 'XPF') then 0
      else 2
    end
  ),
  usd_equivalent = case
    when usd_equivalent_minor is null then null
    else usd_equivalent_minor::numeric / 100::numeric
  end;

alter table public.transfers
  drop column amount_minor,
  drop column fee_minor,
  drop column app_fee_minor,
  drop column usd_equivalent_minor;
