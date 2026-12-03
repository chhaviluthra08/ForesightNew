-- Phase 5: Forecasts table storing model selection, backtest metrics, 30/60/90-day projections, and SHAP attributions.

create table public.forecasts (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  status text not null default 'completed'
    check (status in ('completed', 'insufficient_data', 'failed')),
  granularity text not null default 'monthly'
    check (granularity in ('daily', 'monthly')),
  horizon_days integer not null default 90 check (horizon_days in (30, 60, 90)),
  selected_models jsonb not null default '{}'::jsonb,
  backtest_metrics jsonb not null default '{}'::jsonb,
  forecast_points jsonb not null default '[]'::jsonb,
  horizon_summaries jsonb not null default '{}'::jsonb,
  shap_explanations jsonb not null default '[]'::jsonb,
  limitations jsonb not null default '[]'::jsonb,
  insufficiency_reason text,
  observations_used integer not null default 0 check (observations_used >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index forecasts_business_created_idx
  on public.forecasts (business_id, created_at desc);

create trigger forecasts_set_updated_at
  before update on public.forecasts
  for each row execute function public.set_updated_at();

alter table public.forecasts enable row level security;

create policy forecasts_own
  on public.forecasts
  for all
  to authenticated
  using (
    auth.uid() = user_id
    and exists (
      select 1 from public.businesses b
      where b.id = business_id and b.user_id = auth.uid()
    )
  )
  with check (
    auth.uid() = user_id
    and exists (
      select 1 from public.businesses b
      where b.id = business_id and b.user_id = auth.uid()
    )
  );

grant select, insert, update, delete on public.forecasts to authenticated;
