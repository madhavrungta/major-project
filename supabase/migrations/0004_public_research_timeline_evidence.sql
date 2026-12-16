alter table public.cases
  add column if not exists court text,
  add column if not exists case_number text,
  add column if not exists parties jsonb not null default '[]'::jsonb,
  add column if not exists jurisdiction text,
  add column if not exists filing_date date,
  add column if not exists case_stage text,
  add column if not exists external_references jsonb not null default '[]'::jsonb;

create table public.case_timeline_events (
  id uuid primary key default gen_random_uuid(),
  case_id uuid not null references public.cases(id) on delete cascade,
  created_by uuid not null references auth.users(id) on delete cascade,
  event_date date not null,
  title text not null check (char_length(title) between 2 and 200),
  description text not null default '' check (char_length(description) <= 10000),
  source_type text not null default 'manual' check (source_type in ('manual', 'official', 'provider')),
  source_url text,
  source_label text,
  observed_at timestamptz not null default now(),
  reminder_at timestamptz,
  reminder_completed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (source_type = 'manual' or source_url is not null)
);

create index case_timeline_events_case_date_idx
  on public.case_timeline_events(case_id, event_date desc, created_at desc);
create index case_timeline_events_reminder_idx
  on public.case_timeline_events(reminder_at)
  where reminder_at is not null and reminder_completed_at is null;

create table public.case_timeline_revisions (
  id uuid primary key default gen_random_uuid(),
  event_id uuid not null references public.case_timeline_events(id) on delete cascade,
  case_id uuid not null references public.cases(id) on delete cascade,
  actor_id uuid references auth.users(id) on delete set null,
  changed_at timestamptz not null default now(),
  before_snapshot jsonb not null,
  after_snapshot jsonb not null
);
create index case_timeline_revisions_event_idx
  on public.case_timeline_revisions(event_id, changed_at desc);

create or replace function public.record_case_timeline_revision()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
  new.updated_at = now();
  insert into public.case_timeline_revisions(event_id, case_id, actor_id, before_snapshot, after_snapshot)
  values (
    old.id, old.case_id, auth.uid(), to_jsonb(old), to_jsonb(new)
  );
  return new;
end;
$$;

create trigger case_timeline_events_revision
before update on public.case_timeline_events
for each row execute function public.record_case_timeline_revision();

alter table public.case_timeline_events enable row level security;
alter table public.case_timeline_revisions enable row level security;
create policy "case owners manage their timeline events" on public.case_timeline_events
  for all to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())))
  with check (
    created_by = (select auth.uid())
    and exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid()))
  );
create policy "case owners read timeline revisions" on public.case_timeline_revisions
  for select to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())));
grant select, insert, update on public.case_timeline_events to authenticated;
grant select on public.case_timeline_revisions to authenticated;

alter table public.evidence
  add column if not exists metadata jsonb not null default '{}'::jsonb,
  add column if not exists extraction_status text not null default 'not_supported'
    check (extraction_status in ('not_supported', 'pending', 'extracted', 'failed')),
  add column if not exists extracted_text text,
  add column if not exists updated_at timestamptz not null default now();

create or replace function public.protect_original_evidence()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  if new.case_id <> old.case_id
    or new.original_filename <> old.original_filename
    or new.storage_path <> old.storage_path
    or new.media_type <> old.media_type
    or new.file_size <> old.file_size
    or new.sha256 <> old.sha256 then
    raise exception 'Original evidence identity and hash are immutable';
  end if;
  return new;
end;
$$;
drop trigger if exists evidence_original_immutable on public.evidence;
create trigger evidence_original_immutable
before update on public.evidence
for each row execute function public.protect_original_evidence();

drop policy if exists "case owners manage their evidence" on public.evidence;
create policy "case owners read their evidence" on public.evidence
  for select to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())));
create policy "case owners add their evidence" on public.evidence
  for insert to authenticated
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())));
create policy "case owners update evidence derivatives" on public.evidence
  for update to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())));
revoke delete on public.evidence from authenticated;

create table public.evidence_custody_events (
  id uuid primary key default gen_random_uuid(),
  evidence_id uuid not null references public.evidence(id) on delete cascade,
  case_id uuid not null references public.cases(id) on delete cascade,
  actor_id uuid references auth.users(id) on delete set null,
  action text not null check (action in ('uploaded', 'extracted', 'reviewed', 'downloaded', 'exported')),
  detail jsonb not null default '{}'::jsonb,
  occurred_at timestamptz not null default now()
);
create index evidence_custody_case_time_idx
  on public.evidence_custody_events(case_id, occurred_at desc);
alter table public.evidence_custody_events enable row level security;
create policy "case owners read evidence custody" on public.evidence_custody_events
  for select to authenticated
  using (exists (select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())));
create policy "case owners append evidence custody" on public.evidence_custody_events
  for insert to authenticated
  with check (
    actor_id = (select auth.uid())
    and exists (
      select 1 from public.evidence e
      where e.id = evidence_custody_events.evidence_id
        and e.case_id = evidence_custody_events.case_id
    )
    and exists (
      select 1 from public.cases c
      where c.id = evidence_custody_events.case_id
        and c.owner_id = (select auth.uid())
    )
  );
grant select, insert on public.evidence_custody_events to authenticated;

create or replace function public.record_evidence_upload(
  p_evidence_id uuid,
  p_case_id uuid,
  p_filename text,
  p_storage_path text,
  p_media_type text,
  p_file_size bigint,
  p_sha256 text,
  p_metadata jsonb
)
returns uuid
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
begin
  if auth.uid() is null or not exists (
    select 1 from public.cases c where c.id = p_case_id and c.owner_id = auth.uid()
  ) then
    raise exception 'Case ownership is required';
  end if;
  insert into public.evidence(id, case_id, original_filename, storage_path, media_type, file_size, sha256, metadata, extraction_status)
    values (p_evidence_id, p_case_id, p_filename, p_storage_path, p_media_type, p_file_size, p_sha256, p_metadata, 'not_supported');
  insert into public.evidence_custody_events(evidence_id, case_id, actor_id, action, detail)
    values (p_evidence_id, p_case_id, auth.uid(), 'uploaded', jsonb_build_object('sha256', p_sha256, 'media_type', p_media_type, 'file_size', p_file_size));
  return p_evidence_id;
end;
$$;
revoke all on function public.record_evidence_upload(uuid, uuid, text, text, text, bigint, text, jsonb) from public;
grant execute on function public.record_evidence_upload(uuid, uuid, text, text, text, bigint, text, jsonb) to authenticated;

create or replace function public.record_evidence_extraction(
  p_evidence_id uuid,
  p_case_id uuid,
  p_text text,
  p_method text
)
returns uuid
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
declare
  current_metadata jsonb;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  select metadata into current_metadata from public.evidence
    where id = p_evidence_id and case_id = p_case_id for update;
  if current_metadata is null then raise exception 'Evidence not found'; end if;
  update public.evidence set
    extracted_text = p_text,
    extraction_status = 'extracted',
    metadata = current_metadata || jsonb_build_object('extraction_method', p_method),
    updated_at = now()
    where id = p_evidence_id and case_id = p_case_id;
  insert into public.evidence_custody_events(evidence_id, case_id, actor_id, action, detail)
    values (p_evidence_id, p_case_id, auth.uid(), 'extracted', jsonb_build_object('method', p_method, 'character_count', char_length(p_text)));
  return p_evidence_id;
end;
$$;
revoke all on function public.record_evidence_extraction(uuid, uuid, text, text) from public;
grant execute on function public.record_evidence_extraction(uuid, uuid, text, text) to authenticated;

create or replace function public.record_evidence_analysis(
  p_evidence_id uuid,
  p_metadata jsonb,
  p_methods text[],
  p_findings jsonb,
  p_limitations text[],
  p_provenance_status text
)
returns uuid
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
declare
  evidence_case_id uuid;
  analysis_id uuid;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  select case_id into evidence_case_id from public.evidence where id = p_evidence_id;
  if evidence_case_id is null then raise exception 'Evidence not found'; end if;
  insert into public.evidence_analyses(evidence_id, metadata, methods, findings, limitations, provenance_status)
    values (p_evidence_id, p_metadata, p_methods, p_findings, p_limitations, p_provenance_status)
    returning id into analysis_id;
  insert into public.evidence_custody_events(evidence_id, case_id, actor_id, action, detail)
    values (p_evidence_id, evidence_case_id, auth.uid(), 'reviewed', jsonb_build_object('analysis_id', analysis_id, 'method', p_methods[1], 'provider', p_metadata ->> 'provider', 'model', p_metadata ->> 'model'));
  return analysis_id;
end;
$$;
revoke all on function public.record_evidence_analysis(uuid, jsonb, text[], jsonb, text[], text) from public;
grant execute on function public.record_evidence_analysis(uuid, jsonb, text[], jsonb, text[], text) to authenticated;

drop policy if exists "case owners update private files" on storage.objects;

create table public.public_research_quota (
  quota_date date not null,
  subject_hash char(64) not null,
  request_count integer not null default 0 check (request_count >= 0),
  reserved_cost_usd numeric(12, 6) not null default 0 check (reserved_cost_usd >= 0),
  updated_at timestamptz not null default now(),
  primary key (quota_date, subject_hash)
);
alter table public.public_research_quota enable row level security;
revoke all on public.public_research_quota from anon, authenticated, public;

create or replace function public.consume_public_research_quota(
  p_subject_hash text,
  p_reserved_cost_usd numeric,
  p_daily_budget_usd numeric
)
returns boolean
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  today date := (now() at time zone 'utc')::date;
  current_subject_count integer;
  total_count integer;
  total_reserved numeric;
  daily_budget numeric := least(greatest(p_daily_budget_usd, 0.01), 1.00);
begin
  if auth.uid() is not null or p_subject_hash !~ '^[0-9a-f]{64}$'
    or p_reserved_cost_usd is null or p_daily_budget_usd is null
    or p_reserved_cost_usd < 0 or p_reserved_cost_usd > 0.20 then
    return false;
  end if;
  perform pg_advisory_xact_lock(hashtext('prooftrail-public-research-' || today::text));
  delete from public.public_research_quota where quota_date < today - 7;
  select coalesce(sum(request_count), 0) into total_count
    from public.public_research_quota where quota_date = today;
  select coalesce(sum(reserved_cost_usd), 0) into total_reserved
    from public.public_research_quota where quota_date = today;
  select request_count into current_subject_count
    from public.public_research_quota where quota_date = today and subject_hash = p_subject_hash;
  if total_count >= 10 or coalesce(current_subject_count, 0) >= 2
    or total_reserved + p_reserved_cost_usd > daily_budget then
    return false;
  end if;
  insert into public.public_research_quota(quota_date, subject_hash, request_count, reserved_cost_usd)
    values (today, p_subject_hash, 1, p_reserved_cost_usd)
    on conflict (quota_date, subject_hash) do update
      set request_count = public.public_research_quota.request_count + 1,
          reserved_cost_usd = public.public_research_quota.reserved_cost_usd + excluded.reserved_cost_usd,
          updated_at = now();
  return true;
end;
$$;
revoke all on function public.consume_public_research_quota(text, numeric, numeric) from public, authenticated;
grant execute on function public.consume_public_research_quota(text, numeric, numeric) to anon;
