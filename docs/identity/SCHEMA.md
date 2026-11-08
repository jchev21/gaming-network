# Identity schema (Supabase) — Batch 1

Apply in Supabase SQL editor (or migration) on project `ekxeuyjkquqyglkvdjqr`.

```sql
-- Canonical verified links. One row per (user, provider).
create table if not exists public.identity_links (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  provider text not null check (provider in ('discord', 'x', 'google')),
  provider_user_id text not null,
  provider_username text,          -- display only, never used for authz
  linked_at timestamptz not null default now(),
  last_verified_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb,
  unique (user_id, provider),
  unique (provider, provider_user_id)
);

create index if not exists identity_links_user_id_idx on public.identity_links (user_id);
create index if not exists identity_links_provider_id_idx on public.identity_links (provider, provider_user_id);

-- Append-only audit. Never update/delete from application code.
create table if not exists public.identity_link_audit (
  id bigserial primary key,
  user_id uuid,                    -- may be null for failed anonymous attempts
  provider text not null,
  provider_user_id text,
  action text not null check (action in (
    'link_attempt', 'link_success', 'link_conflict', 'unlink',
    'relink', 'verification_failed', 'session_mismatch'
  )),
  detail jsonb not null default '{}'::jsonb,
  request_id text,
  ip_hash text,                    -- optional, store only hashed
  created_at timestamptz not null default now()
);

create index if not exists identity_link_audit_user_idx on public.identity_link_audit (user_id, created_at desc);
create index if not exists identity_link_audit_provider_idx on public.identity_link_audit (provider, provider_user_id, created_at desc);

-- RLS
alter table public.identity_links enable row level security;
alter table public.identity_link_audit enable row level security;

-- Users can read only their own links
create policy "identity_links_select_own"
  on public.identity_links for select
  using (auth.uid() = user_id);

-- No direct client writes. All mutations go through a privileged edge function / service role.
-- (Service role bypasses RLS; never expose service role to browser.)

-- Audit is write-only from service; users may read their own audit rows if desired
create policy "identity_link_audit_select_own"
  on public.identity_link_audit for select
  using (auth.uid() = user_id);
```

## Application rules (must be enforced in server code)

1. Before inserting a link, `SELECT ... WHERE provider = $1 AND provider_user_id = $2` under a transaction. If a different `user_id` already owns it → `link_conflict`, do not overwrite.
2. `provider_user_id` for Discord and X must match the snowflake / numeric regexes already used in the bot and x-integration.
3. `provider_username` is informational only.
4. Unlink deletes the row from `identity_links` and inserts an audit row; it does not cascade to player_profiles or auth.users.
5. Relink of the same provider to a new ID is treated as unlink + link (two audit rows).

## Rollback

```sql
drop policy if exists "identity_links_select_own" on public.identity_links;
drop policy if exists "identity_link_audit_select_own" on public.identity_link_audit;
drop table if exists public.identity_link_audit;
drop table if exists public.identity_links;
```
