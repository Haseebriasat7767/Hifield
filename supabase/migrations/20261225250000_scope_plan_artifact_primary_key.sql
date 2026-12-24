alter table public.hifield_plan_artifacts
  drop constraint if exists hifield_plan_artifacts_pkey;
alter table public.hifield_plan_artifacts
  add constraint hifield_plan_artifacts_pkey
  primary key (user_id, plan_id, artifact_type, id);