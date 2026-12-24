alter table public.hifield_platform_jobs
  add constraint hifield_platform_jobs_user_id_fkey
  foreign key (user_id) references public.hifield_users(id) on delete cascade;
alter table public.hifield_platform_usage
  add constraint hifield_platform_usage_user_id_fkey
  foreign key (user_id) references public.hifield_users(id) on delete set null;