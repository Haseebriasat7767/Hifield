create table if not exists public.hifield_provider_tasks (
    id text primary key,
    user_id uuid not null references auth.users(id) on delete cascade,
    provider text not null,
    provider_job_id text,
    status text not null,
    model text,
    request_payload jsonb not null default '{}'::jsonb,
    provider_metadata jsonb not null default '{}'::jsonb,
    storage_bucket text,
    storage_object_key text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists idx_hifield_provider_tasks_owner_created
    on public.hifield_provider_tasks(user_id, created_at desc);
create index if not exists idx_hifield_provider_tasks_provider_job
    on public.hifield_provider_tasks(provider, provider_job_id);
alter table public.hifield_provider_tasks enable row level security;
revoke all on public.hifield_provider_tasks from anon, authenticated;
grant select, insert, update, delete on public.hifield_provider_tasks to service_role;
