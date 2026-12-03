-- Phase 3: Private Supabase Storage bucket and uploaded_files tracking table.

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'financial-uploads',
  'financial-uploads',
  false,
  20971520,
  array[
    'text/csv',
    'application/csv',
    'text/plain',
    'application/vnd.ms-excel',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/pdf'
  ]
)
on conflict (id) do update
set
  public = excluded.public,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

create policy financial_uploads_select_own
  on storage.objects
  for select
  to authenticated
  using (
    bucket_id = 'financial-uploads'
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy financial_uploads_insert_own
  on storage.objects
  for insert
  to authenticated
  with check (
    bucket_id = 'financial-uploads'
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create policy financial_uploads_delete_own
  on storage.objects
  for delete
  to authenticated
  using (
    bucket_id = 'financial-uploads'
    and (storage.foldername(name))[1] = auth.uid()::text
  );

create table public.uploaded_files (
  id uuid primary key default gen_random_uuid(),
  business_id uuid not null references public.businesses (id) on delete cascade,
  user_id uuid not null references public.users (id) on delete cascade,
  original_filename text not null,
  file_format text not null check (file_format in ('csv', 'xlsx', 'xls', 'pdf')),
  mime_type text not null,
  file_size_bytes bigint not null check (file_size_bytes > 0),
  storage_bucket text not null default 'financial-uploads',
  storage_path text not null,
  status text not null default 'awaiting_confirmation'
    check (status in ('uploaded', 'awaiting_confirmation', 'confirmed', 'processing', 'processed', 'failed')),
  available_sheets jsonb not null default '[]'::jsonb,
  selected_sheet text,
  detected_columns jsonb not null default '[]'::jsonb,
  column_mapping jsonb not null default '{}'::jsonb,
  data_quality_report jsonb not null default '{}'::jsonb,
  preview_rows jsonb not null default '[]'::jsonb,
  row_count integer not null default 0 check (row_count >= 0),
  error_message text,
  confirmed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index uploaded_files_business_created_idx
  on public.uploaded_files (business_id, created_at desc);

create index uploaded_files_user_id_idx
  on public.uploaded_files (user_id);

create trigger uploaded_files_set_updated_at
  before update on public.uploaded_files
  for each row execute function public.set_updated_at();

alter table public.uploaded_files enable row level security;

create policy uploaded_files_select_own
  on public.uploaded_files
  for select
  to authenticated
  using (
    auth.uid() = user_id
    and exists (
      select 1 from public.businesses b
      where b.id = business_id and b.user_id = auth.uid()
    )
  );

create policy uploaded_files_insert_own
  on public.uploaded_files
  for insert
  to authenticated
  with check (
    auth.uid() = user_id
    and exists (
      select 1 from public.businesses b
      where b.id = business_id and b.user_id = auth.uid()
    )
  );

create policy uploaded_files_update_own
  on public.uploaded_files
  for update
  to authenticated
  using (auth.uid() = user_id)
  with check (
    auth.uid() = user_id
    and exists (
      select 1 from public.businesses b
      where b.id = business_id and b.user_id = auth.uid()
    )
  );

create policy uploaded_files_delete_own
  on public.uploaded_files
  for delete
  to authenticated
  using (auth.uid() = user_id);

grant select, insert, update, delete on public.uploaded_files to authenticated;
