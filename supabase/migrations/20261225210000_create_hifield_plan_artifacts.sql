-- Durable, tenant-scoped production-plan artifacts.
create table if not exists public.hifield_plan_artifacts (
  id text not null,
  user_id text not null references public.hifield_users(id) on delete cascade,
  plan_id text not null,
  artifact_type text not null,
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'active',
  created_at double precision not null,
  updated_at double precision not null,
  constraint hifield_plan_artifacts_pkey primary key (user_id, plan_id, artifact_type, id),
  constraint hifield_plan_artifacts_type_nonempty check (length(trim(artifact_type)) > 0),
  constraint hifield_plan_artifacts_payload_object check (jsonb_typeof(payload) = 'object')
);
create index if not exists idx_hifield_plan_artifacts_owner_plan_type
  on public.hifield_plan_artifacts(user_id, plan_id, artifact_type, created_at);
alter table public.hifield_plan_artifacts enable row level security;
revoke all on public.hifield_plan_artifacts from public, anon, authenticated;
grant all on public.hifield_plan_artifacts to service_role;
