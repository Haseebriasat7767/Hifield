-- Hifield Cloud: multi-tenant PaaS control-plane foundation.
-- Secrets are ciphertext only; plaintext is never stored in this schema.
create table if not exists public.hifield_cloud_services (
  service_id text primary key,
  owner_id text not null,
  name text not null,
  service_type text not null check (service_type in ('static_site','worker','web_service','private_service','background_worker','cron_job')),
  runtime text not null check (runtime in ('cloudflare_worker','static_assets','container')),
  repository_url text,
  repository_branch text not null default 'main',
  root_directory text not null default '.',
  build_command text,
  start_command text,
  region text not null default 'auto',
  plan text not null default 'free',
  status text not null default 'draft' check (status in ('draft','queued','building','live','sleeping','failed','suspended','deleted')),
  production_url text,
  latest_deployment_id text,
  configuration jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(owner_id, name)
);
create index if not exists idx_hifield_cloud_services_owner_updated
  on public.hifield_cloud_services(owner_id, updated_at desc);

create table if not exists public.hifield_cloud_deployments (
  deployment_id text primary key,
  service_id text not null references public.hifield_cloud_services(service_id) on delete cascade,
  owner_id text not null,
  commit_sha text,
  commit_message text,
  trigger_type text not null default 'manual' check (trigger_type in ('manual','git_push','rollback','api')),
  status text not null default 'queued' check (status in ('queued','cloning','building','deploying','live','failed','cancelled')),
  build_log text not null default '',
  error_summary text,
  artifact_ref text,
  preview_url text,
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists idx_hifield_cloud_deployments_owner_service
  on public.hifield_cloud_deployments(owner_id,service_id,created_at desc);
create index if not exists idx_hifield_cloud_deployments_queue
  on public.hifield_cloud_deployments(status,created_at);

create table if not exists public.hifield_cloud_env_vars (
  id text primary key,
  service_id text not null references public.hifield_cloud_services(service_id) on delete cascade,
  owner_id text not null,
  key text not null,
  value_ciphertext bytea not null,
  is_secret boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(service_id,key)
);
create index if not exists idx_hifield_cloud_env_owner_service
  on public.hifield_cloud_env_vars(owner_id,service_id);

create table if not exists public.hifield_cloud_domains (
  id text primary key,
  service_id text not null references public.hifield_cloud_services(service_id) on delete cascade,
  owner_id text not null,
  hostname text not null unique,
  status text not null default 'pending' check (status in ('pending','verifying','active','failed','removed')),
  verification jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.hifield_cloud_logs (
  id bigserial primary key,
  service_id text not null references public.hifield_cloud_services(service_id) on delete cascade,
  deployment_id text references public.hifield_cloud_deployments(deployment_id) on delete set null,
  owner_id text not null,
  level text not null default 'info' check (level in ('debug','info','warn','error')),
  source text not null default 'runtime',
  message text not null,
  created_at timestamptz not null default now()
);
create index if not exists idx_hifield_cloud_logs_service_time
  on public.hifield_cloud_logs(owner_id,service_id,created_at desc);

alter table public.hifield_cloud_services enable row level security;
alter table public.hifield_cloud_deployments enable row level security;
alter table public.hifield_cloud_env_vars enable row level security;
alter table public.hifield_cloud_domains enable row level security;
alter table public.hifield_cloud_logs enable row level security;

revoke all on public.hifield_cloud_services,public.hifield_cloud_deployments,
  public.hifield_cloud_env_vars,public.hifield_cloud_domains,public.hifield_cloud_logs
  from public,anon,authenticated;
grant all on public.hifield_cloud_services,public.hifield_cloud_deployments,
  public.hifield_cloud_env_vars,public.hifield_cloud_domains,public.hifield_cloud_logs
  to service_role;
grant usage,select on sequence public.hifield_cloud_logs_id_seq to service_role;
