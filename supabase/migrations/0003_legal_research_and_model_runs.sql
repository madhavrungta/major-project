create table public.legal_research_documents (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  provider text not null,
  provider_document_id text not null,
  title text not null,
  court text,
  case_number text,
  citation text,
  judgment_date date,
  source_url text not null,
  source_authority text not null,
  source_html text not null,
  full_text text not null,
  metadata jsonb not null default '{}'::jsonb,
  completeness_status text not null check (completeness_status in (
    'retrieved_from_document_endpoint', 'incomplete', 'unknown'
  )),
  retrieved_at timestamptz not null,
  created_at timestamptz not null default now(),
  unique (owner_id, provider, provider_document_id),
  check (octet_length(source_html) <= 5242880),
  check (jsonb_typeof(metadata) = 'object')
);

create table public.legal_research_passages (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  document_id uuid not null references public.legal_research_documents(id) on delete cascade,
  ordinal integer not null check (ordinal > 0),
  paragraph_reference text not null,
  passage_text text not null,
  embedding jsonb,
  created_at timestamptz not null default now(),
  unique (document_id, ordinal),
  check (embedding is null or jsonb_typeof(embedding) = 'array')
);

create index legal_research_documents_owner_date_idx
  on public.legal_research_documents(owner_id, retrieved_at desc);
create index legal_research_documents_provider_id_idx
  on public.legal_research_documents(provider, provider_document_id);
create index legal_research_passages_owner_document_idx
  on public.legal_research_passages(owner_id, document_id, ordinal);

alter table public.legal_research_documents enable row level security;
alter table public.legal_research_passages enable row level security;

create policy "users manage their legal research documents" on public.legal_research_documents
  for all to authenticated
  using (owner_id = (select auth.uid()))
  with check (owner_id = (select auth.uid()));

create policy "users manage their legal research passages" on public.legal_research_passages
  for all to authenticated
  using (
    owner_id = (select auth.uid())
    and exists (
      select 1 from public.legal_research_documents d
      where d.id = document_id and d.owner_id = (select auth.uid())
    )
  )
  with check (
    owner_id = (select auth.uid())
    and exists (
      select 1 from public.legal_research_documents d
      where d.id = document_id and d.owner_id = (select auth.uid())
    )
  );

grant select, insert, update, delete on public.legal_research_documents to authenticated;
grant select, insert, update, delete on public.legal_research_passages to authenticated;

create or replace function public.store_legal_research_document(
  p_provider text,
  p_provider_document_id text,
  p_title text,
  p_court text,
  p_case_number text,
  p_citation text,
  p_judgment_date date,
  p_source_url text,
  p_source_authority text,
  p_metadata jsonb,
  p_source_html text,
  p_full_text text,
  p_completeness_status text,
  p_retrieved_at timestamptz,
  p_passages jsonb
)
returns uuid
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
declare
  saved_document_id uuid;
  passage_item jsonb;
  passage_ordinal integer := 0;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;

  insert into public.legal_research_documents (
    owner_id, provider, provider_document_id, title, court, case_number,
    citation, judgment_date, source_url, source_authority, metadata, source_html,
    full_text, completeness_status, retrieved_at
  ) values (
    auth.uid(), p_provider, p_provider_document_id, p_title, p_court, p_case_number,
    p_citation, p_judgment_date, p_source_url, p_source_authority, p_metadata, p_source_html,
    p_full_text, p_completeness_status, p_retrieved_at
  )
  on conflict (owner_id, provider, provider_document_id) do update set
    title = excluded.title,
    court = excluded.court,
    case_number = excluded.case_number,
    citation = excluded.citation,
    judgment_date = excluded.judgment_date,
    source_url = excluded.source_url,
    source_authority = excluded.source_authority,
    metadata = excluded.metadata,
    source_html = excluded.source_html,
    full_text = excluded.full_text,
    completeness_status = excluded.completeness_status,
    retrieved_at = excluded.retrieved_at
  returning id into saved_document_id;

  delete from public.legal_research_passages
  where document_id = saved_document_id and owner_id = auth.uid();

  if jsonb_typeof(p_passages) <> 'array' then
    raise exception 'Passages must be a JSON array';
  end if;
  for passage_item in select value from jsonb_array_elements(p_passages)
  loop
    passage_ordinal := passage_ordinal + 1;
    insert into public.legal_research_passages (
      owner_id, document_id, ordinal, paragraph_reference, passage_text, embedding
    ) values (
      auth.uid(), saved_document_id, passage_ordinal,
      passage_item ->> 'reference', passage_item ->> 'text', passage_item -> 'embedding'
    );
  end loop;
  return saved_document_id;
end;
$$;

revoke all on function public.store_legal_research_document(
  text, text, text, text, text, text, date, text, text, jsonb, text, text, text, timestamptz, jsonb
) from public;
grant execute on function public.store_legal_research_document(
  text, text, text, text, text, text, date, text, text, jsonb, text, text, text, timestamptz, jsonb
) to authenticated;

create table public.model_runs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references auth.users(id) on delete cascade,
  case_id uuid references public.cases(id) on delete set null,
  task text not null check (task in ('embedding', 'scenario_analysis')),
  provider text not null,
  model text not null,
  prompt_version text,
  input_tokens integer check (input_tokens is null or input_tokens >= 0),
  output_tokens integer check (output_tokens is null or output_tokens >= 0),
  estimated_cost_usd numeric(12, 6),
  used_fallback boolean not null default false,
  created_at timestamptz not null default now()
);

create index model_runs_owner_created_at_idx on public.model_runs(owner_id, created_at desc);
alter table public.model_runs enable row level security;
create policy "users read their model run usage" on public.model_runs
  for select to authenticated using (owner_id = (select auth.uid()));
create policy "users record their model run usage" on public.model_runs
  for insert to authenticated with check (
    owner_id = (select auth.uid())
    and (case_id is null or exists (
      select 1 from public.cases c where c.id = case_id and c.owner_id = (select auth.uid())
    ))
  );
grant select, insert on public.model_runs to authenticated;
