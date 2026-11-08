# Operations schema — Batch 6

Apply only when moving off the JSON stores. The bot modules do not require these tables to run.

```sql
create table if not exists public.code_clipboard (
  id text primary key,
  label text not null,
  sealed text not null,
  audience text not null,
  status text not null check (status in ('queued','claimed','revoked','expired')),
  created_by text not null,
  claimed_by text not null default '',
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  claimed_at timestamptz
);
alter table public.code_clipboard enable row level security;
-- no client policies: service role only

create table if not exists public.feedback_items (
  id text primary key,
  category text not null,
  body text not null,
  source text not null,
  user_id text not null default '',
  contact text not null default '',
  status text not null,
  staff_note text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.feedback_items enable row level security;

create table if not exists public.agent_jobs (
  id text primary key,
  scope text not null,
  agent text not null,
  input_sha256 text not null,
  idempotency_key text not null unique,
  status text not null,
  attempts int not null default 0,
  lease_until timestamptz,
  result_summary text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.agent_jobs enable row level security;
```
