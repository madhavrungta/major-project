alter table public.documents
  add column if not exists extracted_text_path text,
  add column if not exists passage_count integer not null default 0 check (passage_count >= 0);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists cases_set_updated_at on public.cases;
create trigger cases_set_updated_at
before update on public.cases
for each row execute function public.set_updated_at();

update storage.buckets
set public = false,
    file_size_limit = 15728640
where id = 'prooftrail-private';

drop policy if exists "users access files in their own folder" on storage.objects;
drop policy if exists "users upload files in their own folder" on storage.objects;
drop policy if exists "users update files in their own folder" on storage.objects;
drop policy if exists "users delete files in their own folder" on storage.objects;

create policy "case owners read private files" on storage.objects
  for select to authenticated
  using (
    bucket_id = 'prooftrail-private'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1 from public.cases c
      where c.id::text = (storage.foldername(name))[2]
        and c.owner_id = (select auth.uid())
    )
  );

create policy "case owners upload private files" on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'prooftrail-private'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1 from public.cases c
      where c.id::text = (storage.foldername(name))[2]
        and c.owner_id = (select auth.uid())
    )
  );

create policy "case owners update private files" on storage.objects
  for update to authenticated
  using (
    bucket_id = 'prooftrail-private'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1 from public.cases c
      where c.id::text = (storage.foldername(name))[2]
        and c.owner_id = (select auth.uid())
    )
  )
  with check (
    bucket_id = 'prooftrail-private'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1 from public.cases c
      where c.id::text = (storage.foldername(name))[2]
        and c.owner_id = (select auth.uid())
    )
  );

create policy "case owners delete private files" on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'prooftrail-private'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

grant select, insert, update, delete on public.cases to authenticated;
grant select, insert, update, delete on public.documents to authenticated;
grant select, insert, update, delete on public.claims to authenticated;
grant select, insert, update, delete on public.citations to authenticated;
grant select on public.judgments to authenticated;
grant select on public.judgment_paragraphs to authenticated;
grant select, insert, update, delete on public.verification_results to authenticated;
grant select, insert, update, delete on public.evidence to authenticated;
grant select, insert, update, delete on public.evidence_analyses to authenticated;
grant select, insert, update, delete on public.legal_reasoning_reports to authenticated;
grant usage on type public.prooftrail_verification_status to authenticated;

create or replace function public.record_claim_review(
  p_case_id uuid,
  p_claim_text text,
  p_status public.prooftrail_verification_status,
  p_explanation text,
  p_sources jsonb,
  p_method text,
  p_scope_note text,
  p_citation text default null,
  p_citation_presence text default null
)
returns uuid
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
declare
  new_claim_id uuid;
  new_result_id uuid;
begin
  insert into public.claims (case_id, claim_text)
  values (p_case_id, p_claim_text)
  returning id into new_claim_id;

  insert into public.verification_results (
    case_id, claim_id, status, explanation, sources, method, scope_note
  )
  values (
    p_case_id, new_claim_id, p_status, p_explanation, p_sources, p_method, p_scope_note
  )
  returning id into new_result_id;

  if p_citation is not null and p_citation_presence is not null then
    insert into public.citations (case_id, claim_id, citation_text, citation_presence)
    values (p_case_id, new_claim_id, p_citation, p_citation_presence);
  end if;

  return new_result_id;
end;
$$;

revoke all on function public.record_claim_review(
  uuid, text, public.prooftrail_verification_status, text, jsonb, text, text, text, text
) from public;
grant execute on function public.record_claim_review(
  uuid, text, public.prooftrail_verification_status, text, jsonb, text, text, text, text
) to authenticated;
