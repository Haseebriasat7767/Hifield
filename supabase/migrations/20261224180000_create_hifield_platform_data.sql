-- Durable platform usage metering and API worker queue.
create table if not exists public.hifield_platform_usage (
  id text primary key, user_id text, project_id text,
  task text not null, provider text not null, model text not null,
  units double precision not null check (units > 0),
  unit_type text not null, cost_usd double precision not null default 0,
  credits double precision not null default 0, created_at double precision not null,
  metadata jsonb not null default '{}'::jsonb
);
create index if not exists idx_hifield_platform_usage_user_time
  on public.hifield_platform_usage(user_id, created_at desc);
create table if not exists public.hifield_platform_jobs (
  id text primary key, user_id text not null, kind text not null,
  payload jsonb not null default '{}'::jsonb, status text not null,
  attempts integer not null default 0, created_at double precision not null,
  updated_at double precision not null, lease_until double precision,
  result jsonb, error text, lease_token text
);
create index if not exists idx_hifield_platform_jobs_owner
  on public.hifield_platform_jobs(user_id, created_at desc);
create index if not exists idx_hifield_platform_jobs_queue
  on public.hifield_platform_jobs(status, kind, created_at);
alter table public.hifield_platform_usage enable row level security;
alter table public.hifield_platform_jobs enable row level security;
revoke all on public.hifield_platform_usage, public.hifield_platform_jobs from public, anon, authenticated;
grant all on public.hifield_platform_usage, public.hifield_platform_jobs to service_role;

create or replace function public.hifield_claim_platform_job(
  p_lease_token text, p_now double precision, p_lease_seconds integer
) returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare claimed jsonb;
begin
  update public.hifield_platform_jobs
    set status='queued', lease_until=null, lease_token=null, updated_at=p_now
    where status='running' and lease_until is not null and lease_until<p_now
      and kind <> 'orchestrator_shot';

  with candidate as (
    select id from public.hifield_platform_jobs
    where status='queued' and kind <> 'orchestrator_shot'
    order by created_at
    for update skip locked
    limit 1
  ), updated as (
    update public.hifield_platform_jobs j
      set status='running', attempts=j.attempts+1,
          lease_until=p_now+p_lease_seconds, lease_token=p_lease_token, updated_at=p_now
      from candidate c
      where j.id=c.id and j.status='queued'
      returning j.id,j.user_id,j.kind,j.payload,j.lease_until,j.lease_token
  )
  select to_jsonb(updated) into claimed from updated;
  return claimed;
end;
$$;
revoke all on function public.hifield_claim_platform_job(text,double precision,integer) from public, anon, authenticated;
grant execute on function public.hifield_claim_platform_job(text,double precision,integer) to service_role;

create or replace function public.hifield_complete_platform_job(
  p_job_id text, p_lease_token text, p_now double precision, p_result jsonb
) returns boolean
language plpgsql security definer set search_path = ''
as $$
declare changed integer;
begin
  update public.hifield_platform_jobs
    set status='succeeded', result=p_result, lease_until=null,
        lease_token=null, updated_at=p_now
    where id=p_job_id and status='running' and lease_token=p_lease_token
      and lease_until>=p_now and kind <> 'orchestrator_shot';
  get diagnostics changed = row_count;
  return changed = 1;
end;
$$;
revoke all on function public.hifield_complete_platform_job(text,text,double precision,jsonb) from public, anon, authenticated;
grant execute on function public.hifield_complete_platform_job(text,text,double precision,jsonb) to service_role;

create or replace function public.hifield_fail_platform_job(
  p_job_id text, p_lease_token text, p_now double precision, p_error text, p_retry boolean
) returns text
language plpgsql security definer set search_path = ''
as $$
declare final_status text;
begin
  update public.hifield_platform_jobs
    set status=case when p_retry and attempts<3 then 'queued' else 'failed' end,
        error=left(p_error,2000), lease_until=null, lease_token=null, updated_at=p_now
    where id=p_job_id and status='running' and lease_token=p_lease_token
      and lease_until>=p_now and kind <> 'orchestrator_shot'
    returning status into final_status;
  return final_status;
end;
$$;
revoke all on function public.hifield_fail_platform_job(text,text,double precision,text,boolean) from public, anon, authenticated;
grant execute on function public.hifield_fail_platform_job(text,text,double precision,text,boolean) to service_role;

create or replace function public.hifield_usage_summary(p_user_id text)
returns jsonb
language sql stable security definer set search_path = ''
as $$
  with grouped as (
    select task,provider,model,unit_type,
           sum(units) as units,sum(cost_usd) as cost_usd,
           sum(credits) as credits,count(*) as events
    from public.hifield_platform_usage
    where user_id=p_user_id
    group by task,provider,model,unit_type
    order by sum(cost_usd) desc
  ), totals as (
    select coalesce(sum(cost_usd),0) as cost,
           coalesce(sum(credits),0) as credits,count(*) as events
    from public.hifield_platform_usage where user_id=p_user_id
  )
  select jsonb_build_object(
    'totals', (select to_jsonb(totals) from totals),
    'by_model', coalesce((select jsonb_agg(to_jsonb(grouped)) from grouped),'[]'::jsonb)
  );
$$;
revoke all on function public.hifield_usage_summary(text) from public, anon, authenticated;
grant execute on function public.hifield_usage_summary(text) to service_role;
