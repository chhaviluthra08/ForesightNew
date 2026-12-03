-- Phase 6: Risk alerts, evidence-backed recommendations, and assumption-driven scenarios.

create table public.risk_alerts (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  risk_type text not null,
  title text not null,
  description text not null,
  severity text not null check (severity in ('low', 'medium', 'high', 'critical')),
  financial_evidence jsonb not null default '{}'::jsonb,
  relevant_period text not null,
  potential_impact text not null,
  suggested_action text not null,
  rule_logic text not null,
  created_at timestamptz not null default now()
);

create index risk_alerts_business_created_idx
  on public.risk_alerts (business_id, created_at desc);

create table public.recommendations (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  priority text not null check (priority in ('high', 'medium', 'low')),
  title text not null,
  action text not null,
  rationale text not null,
  supporting_figures jsonb not null default '{}'::jsonb,
  estimated_impact text not null,
  assumptions_and_limitations text not null,
  llm_explanation text,
  explanation_source text not null default 'deterministic'
    check (explanation_source in ('gemini', 'deterministic')),
  executive_summary text,
  created_at timestamptz not null default now()
);

create index recommendations_business_created_idx
  on public.recommendations (business_id, created_at desc);

create table public.scenario_runs (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  name text not null,
  assumptions jsonb not null default '{}'::jsonb,
  baseline_summary jsonb not null default '{}'::jsonb,
  simulated_summary jsonb not null default '{}'::jsonb,
  comparison_points jsonb not null default '[]'::jsonb,
  methodology_notes jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index scenario_runs_business_created_idx
  on public.scenario_runs (business_id, created_at desc);

alter table public.risk_alerts enable row level security;
alter table public.recommendations enable row level security;
alter table public.scenario_runs enable row level security;

create policy risk_alerts_own
  on public.risk_alerts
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

create policy recommendations_own
  on public.recommendations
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

create policy scenario_runs_own
  on public.scenario_runs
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

grant select, insert, update, delete on public.risk_alerts to authenticated;
grant select, insert, update, delete on public.recommendations to authenticated;
grant select, insert, update, delete on public.scenario_runs to authenticated;
