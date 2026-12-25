-- Each activity's effort and feel ratings, as Garmin sends them. Applied Dec 25, 2026.
alter table public.user_day_activity
  add column perceived_effort smallint,
  add column workout_feel smallint;
