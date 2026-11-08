# Prop Firm / Trading Account Schema — Batch 5

**Issue:** #97 (also refs #23, #73)

## Legal / product boundaries (non-negotiable)

- **Read-only** official connectors only where a documented API exists and the user has consented.
- **No scraping** of private login pages or undocumented endpoints.
- **No reimbursements, insurance, or guaranteed payouts** without a separate legal/underwriting structure.
- Dispute reports are **moderated community reports**, not adjudication or insurance claims.
- Demo / sample metrics must always be labeled `source: sample`.

## Supabase tables

```sql
-- Firm discovery catalog (staff-curated)
create table if not exists public.firm_catalog (
  id text primary key,                     -- e.g. 'mfp', 'hypernova'
  display_name text not null,
  website_url text,
  api_docs_url text,                       -- must be official docs if connector enabled
  connector_status text not null default 'unavailable'
    check (connector_status in ('unavailable', 'planned', 'beta', 'live')),
  supports_read_only boolean not null default false,
  asset_classes text[] not null default '{}',
  disclosure text not null default '',     -- risk / non-affiliation text
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- User-consented trading account registry (scalable 50–500 per user)
create table if not exists public.trading_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  firm_id text not null references public.firm_catalog(id),
  external_account_ref text not null,      -- firm-side opaque id (never a password)
  label text not null default '',
  currency text not null default 'USD',
  program_size_nominal numeric,            -- marketed program size (not equity)
  equity numeric,                          -- last observed equity (nullable until connected)
  balance numeric,
  drawdown_pct numeric,
  payout_eligible boolean,                 -- only from trustworthy provider fields
  payout_status text check (payout_status is null or payout_status in (
    'unknown', 'not_eligible', 'eligible', 'pending', 'paid', 'rejected'
  )),
  risk_flags jsonb not null default '[]'::jsonb,
  privacy_screen_share boolean not null default true,  -- hide numbers when sharing
  source text not null default 'manual'
    check (source in ('manual', 'connector', 'sample')),
  last_synced_at timestamptz,
  consent_at timestamptz,                  -- when user authorized connector
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, firm_id, external_account_ref)
);

create index if not exists trading_accounts_user_idx
  on public.trading_accounts (user_id);
create index if not exists trading_accounts_firm_idx
  on public.trading_accounts (firm_id);

-- Moderated dispute / nonpayment reports (not insurance)
create table if not exists public.firm_dispute_reports (
  id uuid primary key default gen_random_uuid(),
  reporter_user_id uuid references auth.users(id) on delete set null,
  firm_id text not null references public.firm_catalog(id),
  category text not null check (category in (
    'nonpayment', 'payout_delay', 'terms_change', 'support', 'other'
  )),
  summary text not null,
  evidence_urls text[] not null default '{}',
  status text not null default 'pending'
    check (status in ('pending', 'under_review', 'published', 'rejected', 'withdrawn')),
  staff_note text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists firm_dispute_reports_status_idx
  on public.firm_dispute_reports (status, created_at desc);

-- RLS
alter table public.firm_catalog enable row level security;
alter table public.trading_accounts enable row level security;
alter table public.firm_dispute_reports enable row level security;

-- Catalog is public read
create policy "firm_catalog_public_read"
  on public.firm_catalog for select using (true);

-- Accounts: owner only
create policy "trading_accounts_own"
  on public.trading_accounts for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- Reports: reporter can insert/read own; published are public read
create policy "dispute_insert_own"
  on public.firm_dispute_reports for insert
  with check (auth.uid() = reporter_user_id);

create policy "dispute_select_own_or_published"
  on public.firm_dispute_reports for select
  using (
    auth.uid() = reporter_user_id
    or status = 'published'
  );
```

## Scale target
- Design assumes **50–500 accounts per user** without N+1 UI loads.
- List endpoints must paginate (default 50, max 100).
- Aggregations (equity totals) only across same-currency groups; never silently FX-convert without an explicit rate source.
