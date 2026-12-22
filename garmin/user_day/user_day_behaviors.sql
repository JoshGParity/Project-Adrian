-- Each day's Garmin behavior logs. Applied Dec 22, 2026.
alter table public.user_day
  add column coffee_cups smallint,
  add column ate_healthy boolean,
  add column journaled boolean;
