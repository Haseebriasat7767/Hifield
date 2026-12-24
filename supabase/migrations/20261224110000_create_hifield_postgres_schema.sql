-- Initial PostgreSQL schema for Hifield cloud persistence.
-- API access remains server-only: RLS is enabled and no anon/authenticated
-- policies are created. The backend must verify its own authenticated owner_id.
create table if not exists public.projects (
    project_id text primary key,
    owner_id text not null,
    title text not null,
    description text not null default '',
    genre text not null default 'Drama',
    format text not null default 'Feature film',
    status text not null default 'development',
    data jsonb not null default '{}'::jsonb,
    created_at double precision not null,
    updated_at double precision not null
);
create index if not exists idx_projects_owner_updated
    on public.projects (owner_id, updated_at desc);
create index if not exists idx_projects_updated
    on public.projects (updated_at desc);

create table if not exists public.project_assets (
    asset_id text primary key,
    project_id text not null references public.projects(project_id) on delete cascade,
    owner_id text not null,
    asset_type text not null,
    name text not null,
    media_url text not null default '',
    metadata jsonb not null default '{}'::jsonb,
    created_at double precision not null
);
create index if not exists idx_assets_owner_project_created
    on public.project_assets (owner_id, project_id, created_at desc);

create table if not exists public.continuity_facts (
    fact_id text primary key,
    project_id text not null references public.projects(project_id) on delete cascade,
    owner_id text not null,
    entity_type text not null,
    name text not null,
    canonical_description text not null,
    attributes jsonb not null default '{}'::jsonb,
    status text not null default 'canon',
    source text not null default 'manual',
    created_at double precision not null,
    updated_at double precision not null
);
create index if not exists idx_continuity_owner_project
    on public.continuity_facts (owner_id, project_id, status, entity_type);

create table if not exists public.render_jobs (
    job_id text primary key,
    title text not null default 'Hifield Film',
    owner_id text not null,
    payload jsonb not null,
    status text not null,
    progress integer not null default 0 check (progress between 0 and 100),
    message text not null default '',
    output_url text,
    file_size_bytes bigint,
    duration_seconds double precision,
    attempts integer not null default 0,
    created_at double precision not null,
    updated_at double precision not null
);
create index if not exists idx_render_jobs_owner_created
    on public.render_jobs (owner_id, created_at desc);
create index if not exists idx_render_jobs_queue
    on public.render_jobs (status, created_at);

alter table public.projects enable row level security;
alter table public.project_assets enable row level security;
alter table public.continuity_facts enable row level security;
alter table public.render_jobs enable row level security;
