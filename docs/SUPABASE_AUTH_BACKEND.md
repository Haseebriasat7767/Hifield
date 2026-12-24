# Durable Postgres-backed Hifield authentication

Hifield keeps its existing local SQLite authentication for development. For staging/production, set `HIFIELD_AUTH_BACKEND=supabase` to move Hifield's own account credentials, sessions, refresh-token hashes, and security audit events into the Hifield Supabase Postgres project. This is Hifield's existing first-party authentication implementation backed by Supabase Postgres; it does not use the separate Supabase Auth identity service.

## Required backend environment

- `HIFIELD_AUTH_BACKEND=supabase`
- `SUPABASE_URL=https://<project-ref>.supabase.co`
- `SUPABASE_SERVICE_ROLE_KEY` (backend secret manager only; never a Vite variable)
- `HIFIELD_AUTH_SECRET` (unique random secret, at least 32 characters; keep stable across backend instances)

The migration creates `hifield_users`, `hifield_auth_sessions`, `hifield_auth_refresh_tokens`, and `hifield_security_audit_events`. RLS is enabled on all four tables, browser roles have no table privileges or policies, and the backend service role is the only intended caller. Refresh-token rotation and replay-family revocation are performed by one Postgres RPC with row locking. The RPC is executable only by `service_role`.

The existing Hifield password hashing and signed access-token format are retained, so the frontend's sign-in, registration, refresh and sign-out API contract does not change. User records are never fetched without an owner/user identifier; sessions and audit history are filtered by the authenticated user.

## Activation order

1. Apply the migration `20261224170000_create_hifield_durable_auth_store.sql`.
2. Set the four backend environment variables above in the Render secret manager.
3. Keep `HIFIELD_AUTH_BACKEND=sqlite` until the backend has the secrets and the migration is confirmed.
4. Deploy the backend with `HIFIELD_AUTH_BACKEND=supabase`.
5. Verify registration, login, refresh, current-user, individual session revocation, global revocation and audit-history endpoints before opening staging to users.

No credentials are stored in this repository. Existing SQLite-only accounts are not copied automatically; enable this backend before creating real staging accounts. The currently connected Render workspace has no Hifield service, so no deployed environment has been switched.

## Remaining persistence boundary

This milestone moves account identity/session state and the account security audit trail to Postgres. Usage metering, internal platform jobs and specialist production-planning tables still use their existing SQLite adapters; those need separate repository migrations before Hifield can be considered fully stateless or horizontally scalable.
