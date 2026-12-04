-- Phase 5b: Persist untouched test metrics and split conformal prediction diagnostics on forecasts.

alter table public.forecasts
  add column if not exists test_metrics jsonb not null default '{}'::jsonb,
  add column if not exists conformal_diagnostics jsonb not null default '{}'::jsonb;
