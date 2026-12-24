-- Keep generated film assets private. Access is mediated by the Hifield API
-- using a server-only Supabase secret key; do not expose this bucket publicly.
insert into storage.buckets (id, name, public)
values ('hifield-assets', 'hifield-assets', false)
on conflict (id) do update set public = false;
