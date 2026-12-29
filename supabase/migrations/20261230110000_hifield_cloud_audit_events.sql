create table if not exists public.hifield_cloud_audit_events (
  id text primary key,
  owner_id text not null,
  actor_user_id text not null,
  action text not null,
  resource_type text not null,
  resource_id text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists idx_hifield_cloud_audit_owner_created
  on public.hifield_cloud_audit_events(owner_id, created_at desc);
create index if not exists idx_hifield_cloud_audit_resource
  on public.hifield_cloud_audit_events(resource_type, resource_id);
alter table public.hifield_cloud_audit_events enable row level security;
revoke all on public.hifield_cloud_audit_events from public, anon, authenticated;
grant all on public.hifield_cloud_audit_events to service_role;
