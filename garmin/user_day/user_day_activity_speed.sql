-- Average speed in mph for each activity minute. Applied Dec 5, 2026.
alter table public.user_day_activity_hr
  add column speed_mph numeric;
