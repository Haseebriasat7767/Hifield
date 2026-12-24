-- PostgreSQL render queue leases and atomic multi-worker claiming.
alter table public.render_jobs
    add column if not exists lease_token text,
    add column if not exists lease_until double precision,
    add column if not exists worker_id text;

create index if not exists idx_render_jobs_lease
    on public.render_jobs (status, lease_until, created_at);

create or replace function public.claim_hifield_render_job(
    p_worker_id text,
    p_lease_seconds integer default 3900,
    p_max_attempts integer default 3
)
returns setof public.render_jobs
language plpgsql
security definer
set search_path = public
as $$
declare
    claimed public.render_jobs;
    now_epoch double precision := extract(epoch from clock_timestamp());
begin
    if p_worker_id is null or length(trim(p_worker_id)) = 0 then
        raise exception 'worker id is required';
    end if;

    update public.render_jobs
       set status = 'failed',
           message = 'Render worker lease expired after retry limit.',
           lease_token = null,
           lease_until = null,
           worker_id = null,
           updated_at = now_epoch
     where status = 'processing'
       and lease_until is not null
       and lease_until <= now_epoch
       and attempts >= greatest(p_max_attempts, 1);

    with candidate as (
        select job_id
          from public.render_jobs
         where status = 'queued'
            or (status = 'processing'
                and lease_until is not null
                and lease_until <= now_epoch
                and attempts < greatest(p_max_attempts, 1))
         order by created_at
         for update skip locked
         limit 1
    )
    update public.render_jobs as job
       set status = 'processing',
           progress = 1,
           message = 'Render worker claimed job.',
           attempts = job.attempts + 1,
           lease_until = now_epoch + least(greatest(p_lease_seconds, 60), 86400),
           lease_token = gen_random_uuid()::text,
           worker_id = p_worker_id,
           updated_at = now_epoch
      from candidate
     where job.job_id = candidate.job_id
    returning job.* into claimed;

    if found then
        return next claimed;
    end if;
    return;
end;
$$;

revoke all on function public.claim_hifield_render_job(text, integer, integer) from public;
revoke all on function public.claim_hifield_render_job(text, integer, integer) from anon, authenticated;
grant execute on function public.claim_hifield_render_job(text, integer, integer) to service_role;
