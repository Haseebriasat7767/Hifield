-- Cover the project foreign keys used by owner-scoped asset and continuity queries.
create index if not exists idx_continuity_facts_project_id
  on public.continuity_facts (project_id);

create index if not exists idx_project_assets_project_id
  on public.project_assets (project_id);
