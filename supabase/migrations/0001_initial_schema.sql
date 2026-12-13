create extension if not exists pgcrypto;

create type public.prooftrail_verification_status as enum (
  'Supported',
  'Partially Supported',
  'Unsupported',
  'Contradicted',
  'Unable to Verify'
);

create table public.cases (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 2 and 160),
  facts text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.documents (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  original_filename text not null,
  storage_path text not null unique,
  media_type text not null,
  file_size bigint not null check (file_size between 0 and 15728640),
  sha256 char(64) not null,
  extraction_status text not null check (extraction_status in ('pending', 'extracted', 'failed')),
  extraction_message text,
  created_at timestamptz not null default now()
);

create table public.claims (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  document_id uuid references public.documents(id) on delete set null,
  claim_text text not null check (char_length(claim_text) between 8 and 5000),
  source_reference text,
  created_at timestamptz not null default now()
);

create table public.citations (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  claim_id uuid references public.claims(id) on delete cascade,
  citation_text text not null,
  citation_presence text not null default 'unknown',
  judgment_id uuid,
  paragraph_id uuid,
  created_at timestamptz not null default now()
);

create table public.judgments (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  court text,
  case_number text,
  citation text,
  judgment_date date,
  source_url text,
  source_authority text,
  retrieved_at timestamptz,
  created_at timestamptz not null default now()
);

create table public.judgment_paragraphs (
  id uuid primary key default gen_random_uuid(),
  judgment_id uuid not null references public.judgments(id) on delete cascade,
  paragraph_reference text not null,
  paragraph_text text not null,
  created_at timestamptz not null default now(),
  unique (judgment_id, paragraph_reference)
);

alter table public.citations
  add constraint citations_judgment_id_fkey foreign key (judgment_id)
  references public.judgments(id) on delete set null;
alter table public.citations
  add constraint citations_paragraph_id_fkey foreign key (paragraph_id)
  references public.judgment_paragraphs(id) on delete set null;

create table public.verification_results (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  claim_id uuid references public.claims(id) on delete set null,
  status public.prooftrail_verification_status not null,
  explanation text not null,
  sources jsonb not null default '[]'::jsonb,
  method text not null,
  scope_note text not null,
  created_at timestamptz not null default now()
);

create table public.evidence (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  original_filename text not null,
  storage_path text not null unique,
  media_type text not null,
  file_size bigint not null check (file_size >= 0),
  sha256 char(64) not null,
  created_at timestamptz not null default now()
);

create table public.evidence_analyses (
  id uuid primary key default gen_random_uuid(),
  evidence_id uuid not null references public.evidence(id) on delete cascade,
  metadata jsonb not null default '{}'::jsonb,
  methods text[] not null default '{}',
  findings jsonb not null default '[]'::jsonb,
  limitations text[] not null default '{}',
  provenance_status text not null default 'not_checked',
  created_at timestamptz not null default now()
);

create table public.legal_reasoning_reports (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  report jsonb not null,
  source_references jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index documents_case_id_created_at_idx on public.documents(case_id, created_at desc);
create index claims_case_id_created_at_idx on public.claims(case_id, created_at desc);
create index verification_results_case_id_created_at_idx on public.verification_results(case_id, created_at desc);
create index evidence_case_id_created_at_idx on public.evidence(case_id, created_at desc);

alter table public.cases enable row level security;
alter table public.documents enable row level security;
alter table public.claims enable row level security;
alter table public.citations enable row level security;
alter table public.judgments enable row level security;
alter table public.judgment_paragraphs enable row level security;
alter table public.verification_results enable row level security;
alter table public.evidence enable row level security;
alter table public.evidence_analyses enable row level security;
alter table public.legal_reasoning_reports enable row level security;

create policy "case owners manage their cases" on public.cases
  for all to authenticated
  using (owner_id = auth.uid())
  with check (owner_id = auth.uid());

create policy "case owners manage their documents" on public.documents
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()));

create policy "case owners manage their claims" on public.claims
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()));

create policy "case owners manage their citations" on public.citations
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()));

create policy "authenticated users read legal corpus" on public.judgments
  for select to authenticated using (true);
create policy "authenticated users read judgment paragraphs" on public.judgment_paragraphs
  for select to authenticated using (true);

create policy "case owners manage their verification results" on public.verification_results
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()));

create policy "case owners manage their evidence" on public.evidence
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()));

create policy "case owners manage their evidence analyses" on public.evidence_analyses
  for all to authenticated
  using (exists (
    select 1 from public.evidence e join public.cases c on c.id = e.case_id
    where e.id = evidence_id and c.owner_id = auth.uid()
  ))
  with check (exists (
    select 1 from public.evidence e join public.cases c on c.id = e.case_id
    where e.id = evidence_id and c.owner_id = auth.uid()
  ));

create policy "case owners manage their reports" on public.legal_reasoning_reports
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = auth.uid()));

insert into storage.buckets (id, name, public)
values ('prooftrail-private', 'prooftrail-private', false)
on conflict (id) do nothing;

create policy "users access files in their own folder" on storage.objects
  for select to authenticated
  using (bucket_id = 'prooftrail-private' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "users upload files in their own folder" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'prooftrail-private' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "users update files in their own folder" on storage.objects
  for update to authenticated
  using (bucket_id = 'prooftrail-private' and (storage.foldername(name))[1] = auth.uid()::text)
  with check (bucket_id = 'prooftrail-private' and (storage.foldername(name))[1] = auth.uid()::text);

create policy "users delete files in their own folder" on storage.objects
  for delete to authenticated
  using (bucket_id = 'prooftrail-private' and (storage.foldername(name))[1] = auth.uid()::text);
