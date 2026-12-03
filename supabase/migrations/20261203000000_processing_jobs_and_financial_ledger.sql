-- Phase 4: Financial processing jobs, normalized transactions, and monthly summaries.

create table public.processing_jobs (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  uploaded_file_id uuid references public.uploaded_files (id) on delete set null,
  job_type text not null default 'financial_processing'
    check (job_type in ('financial_processing', 'forecast_generation', 'full_pipeline')),
  status text not null default 'queued'
    check (status in ('queued', 'running', 'completed', 'failed')),
  attempts integer not null default 0 check (attempts >= 0),
  max_attempts integer not null default 3 check (max_attempts >= 1),
  result_summary jsonb not null default '{}'::jsonb,
  error_message text,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index processing_jobs_business_created_idx
  on public.processing_jobs (business_id, created_at desc);

create trigger processing_jobs_set_updated_at
  before update on public.processing_jobs
  for each row execute function public.set_updated_at();

create table public.financial_transactions (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  uploaded_file_id uuid not null references public.uploaded_files (id) on delete cascade,
  transaction_date date not null,
  flow_type text not null check (flow_type in ('income', 'expense')),
  amount numeric(16, 2) not null check (amount >= 0),
  signed_amount numeric(16, 2) not null,
  category text not null,
  category_source text not null default 'source'
    check (category_source in ('source', 'keyword_rule', 'uncategorized')),
  description text,
  running_balance numeric(16, 2),
  row_number integer not null check (row_number >= 1),
  created_at timestamptz not null default now()
);

create index financial_transactions_business_date_idx
  on public.financial_transactions (business_id, transaction_date asc);

create index financial_transactions_file_id_idx
  on public.financial_transactions (uploaded_file_id);

create table public.monthly_financial_summaries (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  period_month date not null,
  total_revenue numeric(16, 2) not null default 0,
  total_expenses numeric(16, 2) not null default 0,
  net_cash_flow numeric(16, 2) not null default 0,
  closing_cash_balance numeric(16, 2),
  transaction_count integer not null default 0 check (transaction_count >= 0),
  income_count integer not null default 0 check (income_count >= 0),
  expense_count integer not null default 0 check (expense_count >= 0),
  expense_breakdown jsonb not null default '{}'::jsonb,
  income_breakdown jsonb not null default '{}'::jsonb,
  has_balance_data boolean not null default false,
  granularity text not null default 'monthly_summary'
    check (granularity in ('daily_transactions', 'monthly_summary')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint monthly_summaries_unique_period unique (business_id, period_month)
);

create index monthly_summaries_business_month_idx
  on public.monthly_financial_summaries (business_id, period_month asc);

create trigger monthly_summaries_set_updated_at
  before update on public.monthly_financial_summaries
  for each row execute function public.set_updated_at();

alter table public.processing_jobs enable row level security;
alter table public.financial_transactions enable row level security;
alter table public.monthly_financial_summaries enable row level security;

create policy processing_jobs_own
  on public.processing_jobs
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

create policy financial_transactions_own
  on public.financial_transactions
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

create policy monthly_financial_summaries_own
  on public.monthly_financial_summaries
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

grant select, insert, update, delete on public.processing_jobs to authenticated;
grant select, insert, update, delete on public.financial_transactions to authenticated;
grant select, insert, update, delete on public.monthly_financial_summaries to authenticated;
