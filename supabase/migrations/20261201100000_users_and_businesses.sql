-- Phase 1: identity and private business workspaces.
-- No financial records and no seed data.

create table public.users (
  id uuid primary key references auth.users (id) on delete cascade,
  email text,
  full_name text,
  avatar_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.businesses (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  name text not null,
  industry text,
  location text,
  currency char(3),
  business_size text,
  reporting_frequency text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint businesses_name_not_blank check (char_length(btrim(name)) > 0),
  constraint businesses_currency_iso check (currency is null or currency ~ '^[A-Z]{3}$')
);

create index businesses_user_id_idx on public.businesses (user_id);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create trigger users_set_updated_at
  before update on public.users
  for each row execute function public.set_updated_at();

create trigger businesses_set_updated_at
  before update on public.businesses
  for each row execute function public.set_updated_at();

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.users (id, email, full_name, avatar_url)
  values (
    new.id,
    new.email,
    coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name'),
    coalesce(new.raw_user_meta_data ->> 'avatar_url', new.raw_user_meta_data ->> 'picture')
  );
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

alter table public.users enable row level security;
alter table public.businesses enable row level security;

create policy users_select_own
  on public.users
  for select
  to authenticated
  using (auth.uid() = id);

create policy users_update_own
  on public.users
  for update
  to authenticated
  using (auth.uid() = id)
  with check (auth.uid() = id);

create policy businesses_select_own
  on public.businesses
  for select
  to authenticated
  using (auth.uid() = user_id);

create policy businesses_insert_own
  on public.businesses
  for insert
  to authenticated
  with check (auth.uid() = user_id);

create policy businesses_update_own
  on public.businesses
  for update
  to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy businesses_delete_own
  on public.businesses
  for delete
  to authenticated
  using (auth.uid() = user_id);

grant select, update on public.users to authenticated;
grant select, insert, update, delete on public.businesses to authenticated;
