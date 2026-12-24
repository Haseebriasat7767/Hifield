-- Durable per-shot and repair provider jobs with fenced worker leases.
create or replace function public.hifield_claim_orchestrator_job(
  p_lease_token text, p_now double precision, p_lease_seconds integer
) returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare claimed jsonb;
begin
  update public.hifield_platform_jobs
     set status = case when attempts >= 3 then 'failed' else 'queued' end,
         lease_until = null, lease_token = null, updated_at = p_now,
         error = case when attempts >= 3 then coalesce(error,'Worker lease expired after maximum attempts.') else error end
   where status='running' and lease_until is not null and lease_until < p_now
     and kind in ('orchestrator_shot','orchestrator_repair');

  with candidate as (
    select id from public.hifield_platform_jobs
     where status='queued' and kind in ('orchestrator_shot','orchestrator_repair')
     order by created_at
     for update skip locked limit 1
  ), updated as (
    update public.hifield_platform_jobs j
       set status='running', attempts=j.attempts+1,
           lease_until=p_now+p_lease_seconds, lease_token=p_lease_token, updated_at=p_now
      from candidate c where j.id=c.id and j.status='queued'
      returning j.id,j.user_id,j.kind,j.payload,j.attempts,j.lease_until,j.lease_token
  )
  select to_jsonb(updated) into claimed from updated;
  return claimed;
end;
$$;
revoke all on function public.hifield_claim_orchestrator_job(text,double precision,integer) from public,anon,authenticated;
grant execute on function public.hifield_claim_orchestrator_job(text,double precision,integer) to service_role;

create or replace function public.hifield_checkpoint_orchestrator_job(
  p_job_id text,p_lease_token text,p_now double precision,p_payload jsonb,p_lease_seconds integer
) returns boolean language plpgsql security definer set search_path = '' as $$
declare changed integer;
begin
 update public.hifield_platform_jobs
    set payload=p_payload,lease_until=p_now+p_lease_seconds,updated_at=p_now
  where id=p_job_id and status='running' and lease_token=p_lease_token
    and lease_until>=p_now and kind in ('orchestrator_shot','orchestrator_repair');
 get diagnostics changed = row_count;
 return changed=1;
end; $$;
revoke all on function public.hifield_checkpoint_orchestrator_job(text,text,double precision,jsonb,integer) from public,anon,authenticated;
grant execute on function public.hifield_checkpoint_orchestrator_job(text,text,double precision,jsonb,integer) to service_role;

create or replace function public.hifield_complete_orchestrator_job(
 p_job_id text,p_lease_token text,p_now double precision,p_result jsonb
) returns boolean language plpgsql security definer set search_path = '' as $$
declare changed integer;
begin
 update public.hifield_platform_jobs
    set status='succeeded',result=p_result,error=null,lease_until=null,lease_token=null,updated_at=p_now
  where id=p_job_id and status='running' and lease_token=p_lease_token
    and lease_until>=p_now and kind in ('orchestrator_shot','orchestrator_repair');
 get diagnostics changed = row_count;
 return changed=1;
end; $$;
revoke all on function public.hifield_complete_orchestrator_job(text,text,double precision,jsonb) from public,anon,authenticated;
grant execute on function public.hifield_complete_orchestrator_job(text,text,double precision,jsonb) to service_role;

create or replace function public.hifield_fail_orchestrator_job(
 p_job_id text,p_lease_token text,p_now double precision,p_error text,p_retry boolean,p_max_attempts integer
) returns text language plpgsql security definer set search_path = '' as $$
declare final_status text;
begin
 update public.hifield_platform_jobs
    set status=case when p_retry and attempts<p_max_attempts then 'queued' else 'failed' end,
        error=left(p_error,2000),lease_until=null,lease_token=null,updated_at=p_now
  where id=p_job_id and status='running' and lease_token=p_lease_token
    and lease_until>=p_now and kind in ('orchestrator_shot','orchestrator_repair')
  returning status into final_status;
 return final_status;
end; $$;
revoke all on function public.hifield_fail_orchestrator_job(text,text,double precision,text,boolean,integer) from public,anon,authenticated;
grant execute on function public.hifield_fail_orchestrator_job(text,text,double precision,text,boolean,integer) to service_role;

create index if not exists idx_hifield_platform_jobs_plan on public.hifield_platform_jobs(user_id,kind,created_at);
