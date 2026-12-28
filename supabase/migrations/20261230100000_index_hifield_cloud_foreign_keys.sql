-- Index service and deployment foreign keys used by the Hifield Cloud control plane.
create index if not exists idx_hifield_cloud_deployments_service
  on public.hifield_cloud_deployments(service_id);
create index if not exists idx_hifield_cloud_domains_service
  on public.hifield_cloud_domains(service_id);
create index if not exists idx_hifield_cloud_logs_service
  on public.hifield_cloud_logs(service_id);
create index if not exists idx_hifield_cloud_logs_deployment
  on public.hifield_cloud_logs(deployment_id);
