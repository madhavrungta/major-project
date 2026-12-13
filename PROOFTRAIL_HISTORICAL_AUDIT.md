    # ProofTrail Historical Audit and Project Surveillance

    **Audit date:** 1 December 2026
    **Scope:** Read-only inspection of the current ProofTrail tree, the original project-prompt attachment, the history visible in this chat, and the parent Git repository. No source code, `.env`, `.data`, migration, or database contents were changed. The `.env` values were not printed; only selected configuration booleans and the storage-mode value were checked. `.data` exists but its contents and target were not inspected.

    ## Evidence and history limits

    This report separates **repository facts** (present code/config), **conversation records** (instructions and command output visible in this thread), and **inferences** (clearly marked). No tool for searching the user's other Codex conversations was available. The history below is therefore not a claim to cover every past ProofTrail chat.

    The ProofTrail folder has no `.git` directory. Git resolves to `C:/Users/rungt/OneDrive/Desktop/coding`; its visible commits concern SESA Website. `git ls-files -- "major project/project"` returned no tracked ProofTrail paths, and the scoped status listed ProofTrail files as untracked. That parent history cannot establish which ProofTrail files were added, modified, or removed. The user supplied a block titled “AGENTS.md instructions” in chat, but no `AGENTS.md` file appears in the current repository inventory.

    ## 1. Executive Summary

    ProofTrail is currently a small, runnable source-document review application for India. Its working core is case CRUD, upload of PDF/DOCX/TXT/Markdown, text extraction, SHA-256 recording, BM25-style lexical retrieval, exact text matching, a review trail, and optional Indian Kanoon judgment search. It has a Next.js/TypeScript frontend and a FastAPI backend.

    At the time of this audit, the effective `.env` setting is `PROOFTRAIL_STORAGE_MODE=local-development`; the Supabase URL and publishable-key entries are empty, and the Indian Kanoon token is absent. The API health URL at `127.0.0.1:8000` did not respond during this audit. The previous chat contains a successful local launch check, but that process is no longer running. Supabase code, migrations, CLI dependency, and local CLI config are present; no Supabase project is linked or verified live.

    The original master prompt describes a much larger legal-reasoning and digital-evidence platform. The current application does not implement automatic claim/citation extraction, semantic/hybrid retrieval, LLM reasoning, digital media analysis, C2PA, timeline checks, or report export. Several future-facing tables exist in the Supabase schema, but tables alone are not working features.

    The most important integrity limitation is the lack of ProofTrail Git history. The current chat and code permit a partial timeline, but file changes before the visible chat cannot be reconstructed reliably.

    ## 2. ProofTrail Development Timeline

    This is an order of decisions visible in the current thread and supplied attachment, not a complete account of all conversations.

    | Order | Instruction or event | Result or present evidence |
    |---|---|---|
    | 1 | The user supplied the “MASTER PROJECT PROMPT — PROOFTRAIL.” It proposed legal claim/citation verification, traceable reasoning, and digital-evidence intelligence, with an MVP-first phased approach. | Current code implements a narrow text-source MVP. The original prompt explicitly allowed phased delivery and warned against claiming unimplemented features. |
    | 2 | The user corrected the working location (“wrong repo”), asked to work in the major-project folder, then asked for project status and a phase-one production-quality implementation. | The current folder is a ProofTrail tree nested inside the parent `coding` repository. There is no independent ProofTrail Git history. |
    | 3 | The user offered to configure Supabase and then reported three concerns: crowded/unreadable UI, uncertainty about Supabase connectivity, and external case information not being fetched during claim review. | Current code has separate **Find judgments** and **Verify claim** workflows. Verification explicitly uses the case's uploaded documents only. Indian Kanoon search is an optional, separate connector. |
    | 4 | The user asked for a more polished UI and step-by-step Supabase setup. | The current frontend has a case dashboard, a creation dialog, a dedicated case route, and URL query tabs. The README documents CLI migration setup. |
    | 5 | A user-supplied workspace instruction block named **SESA Website Engineering Rules** specified Next.js 15, strict TypeScript, Tailwind, Supabase, Vercel, and SESA branding. | The framework choices mostly align. The SESA department-platform product goal conflicts with the ProofTrail identity in the master prompt. No on-disk `AGENTS.md` resolves whether this block was intended for this project. |
    | 6 | The user explicitly requested the redesign plus Supabase scaffold, a new empty Supabase project, preservation of local `.data`, CLI migrations instead of SQL-editor setup, and clear separation of external judgment search from uploaded-document verification. | `supabase` is in `package.json`, `supabase/config.toml` exists, the two migrations remain, and `.data` is still present. The remote project was not created/linked/applied in the inspected state. |
    | 7 | The user said “run the program.” In the visible prior run, `.env` was copied from `.env.example`, both servers started, and API health, frontend, and API docs returned HTTP 200. | At this audit, `.env` still selects local mode but the backend health endpoint is unavailable. No application data was read for this audit. |
    | 8 | The current instruction requests a historical audit only, prohibits implementation changes, and says to save a report only if absent. | The target report did not exist, so this report is the only file created for this audit. |

    ## 3. Historical Developer Instructions

    ### Original project requirements

    The master prompt (user-supplied attachment) calls ProofTrail an India-focused legal research and evidence platform. It proposes three modules: legal claim/citation verification, traceable legal reasoning, and digital-evidence intelligence. It also explicitly says to ship a useful MVP in phases, preserve useful existing code, and never describe a feature as implemented unless it works.

    Its preferred stack is Next.js/React/TypeScript/Tailwind; Python/FastAPI/Pydantic; Supabase for PostgreSQL/Auth/Storage; and configurable AI/retrieval services including BGE-M3, BM25, and hybrid retrieval. It suggests PyMuPDF, `python-docx`, OCR, image/media metadata, FFmpeg, and C2PA where feasible. React Flow and Docker are optional, not hard requirements.

    The milestone definition asks for case and document workflows, extraction, claims, retrieval, structured verification with clear supported/unsupported/contradicted/unverifiable distinctions, source passages, honest failures, and automated critical-path tests. The same prompt allows a smaller tested slice rather than pretending the full milestone is complete.

    ### Later user decisions visible in this thread

    The user narrowed the near-term target to phase one and a readable, polished frontend. They asked to keep local `.data` separate from a new empty Supabase project, use the CLI migration flow, and explain setup. The latest explicit product decision before this audit was that external judgment search remains separate from claim review against uploaded documents.

    The **latest and controlling instruction for this turn** is audit-only: inspect, report, do not implement, and wait for explicit approval after presenting the audit. No source edits or remote actions were performed for this audit.

    ### SESA instruction conflict

    The supplied “AGENTS.md instructions” say the product goal is a SESA department platform and require the SESA palette. This differs from ProofTrail's legal-research identity. The stack constraints (Next.js 15, strict TypeScript, Tailwind, Supabase) align with ProofTrail, and the current palette is navy/ivory/gold, but the product identity conflict is unresolved. As the instruction block is not present as a repository file and the current request explicitly identifies ProofTrail, it should not silently replace the ProofTrail product requirements.

    ## 4. Current Technology Stack

    | Area | Current state | Status |
    |---|---|---|
    | Frontend | Next.js App Router, React, strict TypeScript, Tailwind CSS v4 via CSS import, custom local components/styles. Next is declared `^15.5.4`; the prior build output used Next 15.5.28. | Implemented. No shadcn package, Framer Motion, or React Flow dependency is present. |
    | Backend | Python FastAPI with Pydantic schemas. | Implemented. |
    | Database | Local-development mode uses JSON metadata under `.data`. Supabase PostgreSQL is accessed through PostgREST over HTTPX when configured; there is no direct PostgreSQL driver. | Local mode active. Supabase configured in code/schema but not connected to a live project. |
    | Authentication | Supabase Auth through `@supabase/ssr`; middleware refreshes claims; API checks a bearer token against Supabase Auth. | Implemented in Supabase mode; bypassed in local-development mode. Live auth is unverified. |
    | File storage | Local mode writes originals/extracted text under `.data`; Supabase mode writes to the private `prooftrail-private` bucket using the signed-in user's token. | Both code paths implemented; live Supabase Storage is unverified. |
    | AI/LLM | The API health response sets `ai_provider_configured` to false. No LLM SDK/provider integration is in requirements or package dependencies. | Not implemented/configured. |
    | Retrieval | Custom BM25-style lexical scoring plus exact normalized phrase matching. | Implemented baseline; no embeddings, vector store, or hybrid retrieval. |
    | Legal data | Optional Indian Kanoon search via HTTPX, with server-side token; manual public search URL when no token is configured. | Implemented in code; token absent at audit. It is a search-lead feature, not claim verification. |
    | Document processing | PyMuPDF for PDF, python-docx for DOCX, UTF-8 text/Markdown; page/paragraph/table references; size/type limits. | Implemented. No OCR. |
    | Digital evidence | No image/video/audio analysis dependencies or service modules. | Not implemented. |
    | CLI/migrations | Supabase CLI declared `^2.122.0`; `supabase/config.toml`, `0001_initial_schema.sql`, `0002_phase_one_runtime.sql`. | Local scaffold exists; no project link or live migration result. |
    | Deployment | README gives local commands and production environment guidance. No `vercel.json` or `.github/workflows` was present in the ProofTrail tree. | Vercel is a stated workspace preference, not configured deployment. |
    | Testing | Pytest, FastAPI TestClient, mocked Supabase HTTP transport. ESLint and Next production build scripts. | Backend tests cover API paths; no frontend/browser test suite. |

    Evidence: `package.json`, `backend/requirements.txt`, `backend/app/config.py`, `backend/app/main.py`, `backend/app/legal_sources.py`, `backend/app/retrieval.py`, `backend/app/verification.py`, `supabase/config.toml`, and `README.md`.

    ## 5. Architecture Evolution

    The original proposal is a configurable legal intelligence platform with several modular services and a broad normalized schema. The actual architecture is a simpler two-process MVP:

    1. Next.js client pages call a FastAPI API using `src/lib/api.ts`.
    2. FastAPI chooses between local JSON/file storage and Supabase REST/Storage based on environment configuration.
    3. Document ingestion extracts text to passages and computes a SHA-256 digest.
    4. Verification searches only those extracted passages; it does not use Indian Kanoon results.
    5. The review result stores explanation, scope, and selected passages for later history display.

    The original prompt permits phased delivery, so the absent AI and evidence modules are not necessarily architectural reversals. They are unimplemented phases. The clearest architectural change in the visible history is the frontend: before the redesign, `src/app/page.tsx` contained the case list and all workflow sections on one screen; it is now a dashboard, while `src/app/cases/[caseId]/page.tsx` contains the dedicated case workspace and selected tab panels. The older CSS had an appended readability override; the current stylesheet is consolidated.

    One incomplete part of the latest tab plan: the UI renders only the selected panel, but the case route fetches the full `GET /api/cases/{case_id}` detail response, which includes all documents and verification results for every tab. Document text and external search are fetched on demand, but tab-level data loading is not fully separated.

    ## 6. Current Repository Structure

    ```text
    src/app/                       Next.js dashboard, case route, login, callback, global CSS
    src/components/                Shared workspace shell/header
    src/lib/                       API client, shared types, Supabase clients
    backend/app/                   FastAPI routes, auth/config, storage, extraction, retrieval,
                                verification, Indian Kanoon, Supabase gateway/repository
    supabase/config.toml           Supabase CLI local project config
    supabase/migrations/           Initial schema and phase-one runtime changes
    tests/test_workflow.py         Local workflow and mocked Supabase tests
    README.md                      Setup, behavior, checks, remaining phases
    .env.example                   Placeholder environment keys
    .env                           Present; values were not exposed
    .data/                         Present; contents were not inspected
    ```

    The frontend types in `src/lib/prooftrail-types.ts` mirror backend Pydantic schemas manually; there is no OpenAPI type-generation step. The case panels currently share one route file rather than separate component files.

    ## 7. Feature Evolution Matrix

    “Original requirement” below refers to the master prompt; “latest direction” refers to instructions visible in this thread. Status is based on current code, not table names or UI labels.

    | Feature | Original requirement | Latest direction | Verified implementation and status | Evidence / remaining gap |
    |---|---|---|---|---|
    | 1. Case management | Create/select cases and preserve ownership. | Case list first; one Create case action; case opens in a focused workspace. | **Implemented locally.** Create/list/get/update/delete exist. Supabase CRUD path exists but is not live-tested. | `backend/app/main.py`; `backend/app/storage.py`; `backend/app/supabase_repository.py`; `src/app/page.tsx`; `src/app/cases/[caseId]/page.tsx`. |
    | 2. Document ingestion | Secure upload, type/size checks, hash, extraction, references, failures. | Upload legal documents and use them for claim review. | **Partially implemented.** PDF/DOCX/TXT/MD, 15 MiB API limit, extraction status, SHA-256, page/paragraph/table passages. No scanned OCR; only legal-document extensions accepted. | `backend/app/main.py`; `backend/app/documents.py`; `backend/app/config.py`. |
    | 3. Legal claim extraction | Extract propositions, dates, entities, quotations and spans from documents. | No later instruction in visible history adds automatic extraction. | **Not implemented.** User types a claim into the Verify claim form. | `src/app/cases/[caseId]/page.tsx`; no extraction service/API. |
    | 4. Citation extraction | Extract citation strings and link to authorities. | Citation string can be entered during claim review. | **Manual check only.** The string is checked for presence in uploaded extracted text; no automatic extraction. | `backend/app/verification.py`; `backend/app/schemas.py`. |
    | 5. Legal source retrieval | Prefer authoritative India sources and source adapters. | External search must stay separate from uploaded-source claim review. | **Partially implemented.** Optional Indian Kanoon search returns up to five leads; manual link works without a token. No India Code or official court adapter; no connection from search results into verification. | `backend/app/legal_sources.py`; `src/app/cases/[caseId]/page.tsx`; token absent. |
    | 6. Hybrid search | BM25 + BGE-M3 semantic retrieval, combine/rerank. | No later change to retrieval algorithm visible. | **BM25-style keyword baseline only.** No embeddings, pgvector, fusion, or reranker. | `backend/app/retrieval.py`; dependency lists. |
    | 7. Legal claim verification | Distinguish support, partial support, contradiction, unsupported, unknown using real sources. | Verify only against this case's uploaded documents. | **Narrow heuristic implemented.** Exact normalized whole-claim sequence in a passage yields `Supported`; otherwise lexical hits may be shown but status is `Unable to Verify`. This code does not emit `Partially Supported`, `Unsupported`, or `Contradicted`. It expressly says text match does not validate legal meaning/current validity. | `backend/app/verification.py`; `backend/app/schemas.py`; UI scope language. |
    | 8. Traceable legal reasoning | Facts → issues → rules → application → counterarguments → gaps/next steps, linked to sources. | No visible later implementation request beyond review history. | **Basic traceability only.** Each result stores explanation, scope, passage references. No structured legal reasoning engine/report. | `backend/app/verification.py`; `verification_results` schema. |
    | 9. Digital evidence analysis | Images/video/audio plus metadata, integrity, provenance, inconsistencies. | No later user instruction implementing it. | **Not implemented.** Schema has `evidence` and `evidence_analyses` tables, but there is no upload route/UI or analysis service. The document upload allowlist excludes media. | `supabase/migrations/0001_initial_schema.sql`; `backend/app/config.py`; no matching backend route. |
    | 10. SHA-256 integrity | Hash original evidence and preserve analysis record. | Document upload/hash is part of current product. | **Partially implemented.** SHA-256 is computed and stored for uploaded legal documents. There is no evidence-analysis record or later re-hash/integrity comparison. | `backend/app/main.py`; `documents`/`evidence` schema. |
    | 11. Metadata analysis | File timestamps, EXIF, media properties, limitations. | No later change. | **Not implemented.** The app records basic upload filename, MIME type, size, and hash; it does not extract EXIF or media metadata. | `backend/app/main.py`; `backend/app/documents.py`; requirements. |
    | 12. C2PA provenance | Verify credentials and label missing/invalid/unavailable. | No later change. | **Not implemented.** No C2PA dependency or code. | Search of app code and dependencies; README lists C2PA as future work. |
    | 13. Timeline inconsistency detection | Compare metadata timestamps with case facts and flag uncertainty. | No later change. | **Not implemented.** No analysis pipeline or finding model. | No matching service/route; schema only has generic analysis JSON columns. |
    | 14. Consolidated report generation | Export legal review and evidence findings. | No later implementation request in visible history. | **Not implemented.** `legal_reasoning_reports` exists in SQL, but no report API, UI, or export. | `supabase/migrations/0001_initial_schema.sql`; README remaining phases. |

    ### Additional later-requested features

    | Feature | Current status |
    |---|---|
    | Readable premium dashboard, responsive layout, navy/ivory/gold, serif headings | Implemented in `src/app/globals.css` and `src/app/page.tsx`; breakpoints and reduced-motion rules exist. No visual browser review was performed in this audit. |
    | Accessible Create case dialog | Implemented with native `<dialog>.showModal()`, title association, close button and native Escape behavior. Not browser/keyboard-tested in this audit. |
    | URL-backed case tabs | Implemented as links using `?tab=overview|documents|judgments|verify|history`; page reads the query and conditionally renders one panel. Direct refresh/back behavior follows Next navigation, but was not interactively tested in this audit. |
    | Supabase connection indicator and sign-in | Code exists and reports connected only after auth plus a successful case query. Current config is local, so that state has not been observed against a live Supabase project. |
    | Optional Indian Kanoon connector | Implemented server-side with an API token and manual-search fallback. Token absent in current `.env` state. |
    | Supabase onboarding instructions | Implemented in README; CLI package/config are present. Remote setup remains incomplete. |

    ## 8. Actual Implementation Status

    ### Frontend

    - `/` loads the case list and has a single primary create action with a modal.
    - `/cases/[caseId]?tab=...` displays a case header and the selected panel.
    - Overview links to document/history sections; Documents upload and read extracted text; Find judgments searches the optional external connector or manual site; Verify claim submits a claim and optional citation; History shows stored results and passage excerpts.
    - Login/signup uses Supabase Auth. `next` is validated as a local path before redirect. In contrast, the email callback route always returns to `/`, so a confirmation link does not preserve a requested case deep link.
    - The case route obtains all case detail in one request; it does not call separate endpoints per tab.

    ### Backend and API

    `backend/app/main.py` exposes `/api/health`, `/api/legal/search`, and case/document/review endpoints. Local mode reads/writes JSON and files. Supabase mode delegates to `supabase_repository`, authenticates a user token via `supabase_gateway.verify_access_token`, and uses that same token for PostgREST and Storage. Upload extraction runs in a thread pool but remains synchronous from the HTTP request's perspective; no background job system exists.

    The verifier's `Supported` state means only that the normalized complete claim sequence appears in one extracted passage. Keyword-only matches are not declared supported. Citation presence similarly does not prove the authority exists. These limits are communicated in response explanations, scope notes, UI text, and README.

    ### Database and configuration

    `0001_initial_schema.sql` defines cases, documents, claims, citations, judgments/paragraphs, verification results, evidence/analyses, and legal reasoning reports. It enables RLS and adds ownership policies. `0002_phase_one_runtime.sql` adds extracted-text references/counts, update timestamps, private-bucket limits/policies, and the `record_claim_review` RPC. This shows intended Supabase schema state only; there is no live project to confirm what was applied.

    Safe inspection of `.env` found local-development mode and no Supabase URL/publishable key or Indian Kanoon token. The API health check could not connect to `127.0.0.1:8000` during this audit. A `.data` directory exists; its records were not read. No cross-account live test was possible.

    ### Testing and runtime evidence

    The visible prior conversation recorded 13 backend tests passing, frontend lint passing, and a Next production build succeeding. It also recorded HTTP 200 for the frontend, `/api/health`, and API docs during the earlier local launch. Those are historical command outputs, not re-executed audit tests. No browser automation or frontend tests are in the repository. The current API is unavailable, and live Supabase migration/Auth/storage behavior is unverified.

    ## 9. Codex Claims vs Verified Implementation

    | Prior claim in this thread | Audit result |
    |---|---|
    | The single-screen workflow was redesigned. | **Verified in source:** dashboard and separate case route exist; tabs conditionally show panels. The API still fetches full case details for every tab, and no interactive visual test was run. |
    | Supabase CLI and config were added while preserving migrations. | **Verified in source:** `supabase` appears in `package.json`; `config.toml` exists; both migration files remain. This proves local scaffolding only. |
    | Supabase is not connected yet. | **Still true:** `.env` reports local mode and empty Supabase URL/key entries. No project link or remote migration test is recorded. |
    | Local program was run successfully. | **Historically verified:** prior transcript records both servers and HTTP 200 responses. **Not current:** API did not respond during this audit. |
    | Backend tests, lint, build passed. | **Historically verified:** prior transcript has passing outputs (13 backend tests, clean lint, successful build). Not rerun under this read-only audit instruction. |
    | UI supports responsive/mobile and reduced motion. | **Partially verified:** CSS breakpoints and `prefers-reduced-motion` rules exist; actual rendering, keyboard dialog behavior, direct tab refresh, and browser Back were not verified in a browser. |

    No claim of live Supabase functionality is supported by the repository/configuration inspected here.

    ## 10. Added, Modified, Replaced, and Removed Components

    ### What the visible conversation supports

    Before the redesign, a prior inspection in this thread showed one large `src/app/page.tsx` with case management, documents, external search, verification, and history together, plus a long appended readability CSS override. Current source shows that dashboard/workspace separation was introduced: `src/app/page.tsx` is now the case index; `src/app/cases/[caseId]/page.tsx` holds tabs; `src/components/workspace-shell.tsx` centralizes access/header; `src/lib/prooftrail-types.ts` centralizes frontend types; `src/app/globals.css` is consolidated. The thread also records `package.json`/lockfile changes, `supabase/config.toml`, README setup edits, and `.gitignore` for `supabase/.temp/`.

    ### What cannot be reconstructed

    Because the entire ProofTrail subtree is untracked in the parent SESA repository, Git cannot tell when its backend, tests, migrations, or other modules were added or whether older modules were deleted/replaced. There are no ProofTrail commits, branches, or file diffs available. The original repository state before ProofTrail code was placed here is unknown. Do not use SESA commits as ProofTrail change history.

    ## 11. Contradictions and Unresolved Decisions

    1. **SESA vs ProofTrail identity:** the user-provided AGENTS block says department website/SESA; the project prompt and current code say ProofTrail. The framework rules overlap, but the product goal is unresolved. There is no on-disk AGENTS file to confirm scope.
    2. **Full platform vs phase-one MVP:** the original prompt lists LLM reasoning, hybrid retrieval, evidence intelligence, and export, but explicitly phases them and permits a smaller MVP. Later user requests focus on phase one. These are best read as future goals rather than evidence of a rejected architecture.
    3. **External judgments in claim review:** the user's earlier concern expected real defamation cases to be fetched for review. The later explicit plan says keep external search separate and claims scoped to uploaded documents. The current code follows that latest instruction. If automatic external-source claim verification is still desired, it is a future feature requiring a new explicit decision.
    4. **Supabase setup state:** the user chose a new empty project, but the project reference and remote account setup are absent. The repository cannot determine if a project was created outside the workspace. Current `.env` contains no URL/key, and there is no live connection evidence.
    5. **Git ownership:** ProofTrail is under a Git root whose tracked history is SESA Website, while the ProofTrail files are untracked. Whether to create a separate repository or add this subtree to a dedicated ProofTrail repository is unresolved.
    6. **“Production level” scope:** no deployment target or live Supabase setup is currently provided; no acceptance criteria beyond phase one are visible. Production readiness cannot be concluded from passing local tests alone.

    ## 12. Repository Health

    ### Strengths

    - Frontend/backend responsibilities are separated and request/response models are typed.
    - Local workflows have isolated tests; the visible run passed 13 tests.
    - Upload extension and size limits, SHA-256, extraction failure states, and source references are present.
    - Review wording avoids treating keyword overlap as proof and labels scope.
    - Optional external search has timeout/error handling and strips HTML/script content from returned snippets.
    - Supabase requests use the authenticated user's token; the code does not require a service-role key.
    - Local storage uses a lock and atomic temp-file replacement for metadata writes.
    - The UI has loading/empty/error states, keyboard focus styles, responsive breakpoints, and reduced-motion handling.

    ### Gaps and debt

    - **Git provenance:** no tracked ProofTrail baseline makes code review, regression attribution, and safe change tracking difficult.
    - **Large route module:** case loading, mutations, and all tab panels are concentrated in one long client file. The shared types are manually duplicated from Pydantic.
    - **Over-fetching:** every tab fetches all case details, including all review records and document metadata.
    - **No frontend tests:** no automated check covers query-tab refresh/back, modal keyboard behavior, responsive layouts, or authentication redirects.
    - **Local mode security:** local principal is a constant identity with no account separation; README documents it for trusted-machine development only.
    - **No live integration verification:** RLS, project Auth redirects, private bucket policy, database migration tracking, email behavior, and two-account isolation remain untested.
    - **Processing reliability:** uploads are handled synchronously; no queue/retry model for larger or slow files. Scanned PDFs fail without OCR.
    - **Schema ahead of services:** evidence and reasoning-report tables are placeholders relative to the working API.
    - **Dependency health:** no dependency vulnerability audit was run during this audit. The prior npm install log reported zero vulnerabilities at install time, but that is not a current audit.
    - **Runtime observation:** backend was not listening at the audit URL; the historical prior successful run does not establish present availability.

    ## 13. Security and Reliability Observations

    - `.env` is ignored by `.gitignore`; this audit did not print secrets. The current inspected mode and booleans show no Supabase credentials configured. Do not commit the local `.env`.
    - Supabase auth validation and data requests use the user's bearer token; the backend uses the publishable key as the API key and does not use a service-role credential.
    - SQL enables RLS for application tables. Case/document/review/evidence/report policies generally bind access to case ownership. The private bucket is created by migration.
    - The storage-object delete policy in migration 0002 checks that the object's first path segment equals the current user ID, but unlike the read/insert/update policies, it does not also verify that the second path segment refers to a case owned by that user. The user-ID prefix still limits deletion to that user's namespace, but the policy is less consistent and could leave orphan-file cleanup broader than intended.
    - Local mode has no multi-user isolation. A fixed local principal is used and the JSON store is shared. This is not suitable for confidential multi-user production use.
    - Uploads are limited by extension and byte count; the code does not perform malware scanning or comprehensive content-type sniffing. DOCX expanded archive size is bounded. Unsupported/scanned files are reported as extraction failures rather than treated as verified.
    - The database schema/RLS has only mocked Supabase test coverage in this repository. A mock does not establish that the live project's SQL, JWT policies, bucket settings, or provider configuration work.
    - The current external search is a lead finder. It sends the user-entered query to Indian Kanoon only when invoked; it is not used to decide the claim status.

    ## 14. Missing Features

    The major planned but absent capabilities are automatic claim/citation extraction, semantic/hybrid retrieval and BGE-M3 embeddings, authoritative India Code/court adapters, citation existence and precedential-status checks, legal reasoning generation, image/audio/video evidence ingestion, EXIF/media metadata, C2PA verification, timeline inconsistency analysis, consolidated report export, and a manually reviewed evaluation dataset. These absences are also listed as future work in `README.md`.

    Phase-one work still missing for a production-ready deployment is not primarily more UI: it is an actual Supabase project link, migration dry-run/apply, configured environment values and Auth URLs, live private upload/read/delete checks, and a two-account ownership test. The local-development mode is active at audit time.

    ## 15. Recommended Next Steps

    These are recommendations for review; no implementation was performed.

    1. **Establish repository ownership first.** Put ProofTrail under its own Git repository or a clearly intended tracked path. Avoid treating the parent SESA Website Git history as ProofTrail history.
    2. **Complete the phase-one Supabase milestone.** Create the empty project, CLI login/link, inspect `db push --dry-run` for exactly the two migrations, apply them, configure `.env` and Auth callback URLs, then validate sign-in, CRUD, private uploads/extracted text, cleanup, and cross-account denial. Do not import `.data` unless the user changes the explicit no-import decision.
    3. **Run browser acceptance checks.** Verify desktop/mobile layouts, keyboard dialog open/close/focus, each direct `?tab=` URL, reload, browser Back/Forward, and the auth return path. Add frontend tests after the behavior is agreed.
    4. **Finish the current tab architecture.** If “load only selected tab's content” remains required, split the case detail endpoints or defer fetching documents/history until their tabs open.
    5. **Then implement the originally prioritized phase two carefully.** Add claim/citation extraction and source adapters only with clear provenance; distinguish string presence from authority existence and proposition support. Build an evaluation set before expanding status automation.
    6. **Defer evidence intelligence until it has measurable, narrow methods.** Add supported file types, metadata/provenance tools, limitations, and evaluation before presenting any forensic conclusion.

    Preserve the narrow source-scope language, private-by-default Supabase design, migration files, local fallback tests, local `.data` until separately authorized, and honest unsupported-state messaging.

    ## 16. Final Verdict

    1. **What exactly is ProofTrail today?** A local-first legal case/document workspace with source-passage review and optional separate Indian Kanoon search.
    2. **How has it evolved from the original idea?** The broad legal reasoning/evidence platform has been narrowed to a document-grounded phase-one slice; the visible frontend evolved from one crowded page to a dashboard and query-tab case workspace.
    3. **What is the actual current technology stack?** Next.js 15, React 19, strict TypeScript, Tailwind CSS 4, FastAPI/Pydantic, JSON/files in the current local mode, optional Supabase Auth/Postgres/Storage via REST, custom BM25-style retrieval, PyMuPDF/python-docx, and pytest/ESLint/Next build.
    4. **Which developer instructions are latest and authoritative?** The latest user instruction in this turn requires audit-only, no implementation, and an audit report. For product behavior, the latest visible ProofTrail-specific decision keeps claim verification on uploaded documents and external judgment search in its own tab. The SESA-branded instruction block remains a scope conflict.
    5. **Which features are genuinely functional?** Local case CRUD, supported document upload/extraction/hash, lexical retrieval, exact phrase-based source review, history, optional external search code, and a UI that separates those tasks. Supabase paths are implemented but not live-verified.
    6. **Which features are incomplete or only visual?** Structured legal reasoning, automatic extraction, hybrid retrieval, authoritative citation verification, digital evidence, C2PA, timeline analysis, report export, and evaluation. Schema tables for some of these are not functional features.
    7. **What changes made the original architecture outdated?** The active plan is now a small document-grounded MVP with optional external search; the original AI/reasoning/evidence breadth is future work. No evidence supports deleting the broader schema. The SESA rules may be unrelated to this project.
    8. **What should be preserved?** Source traceability, verification limitations, private-storage/RLS approach, migration history, local tests, separation of external search from uploaded-source review, and the explicit decision not to import `.data`.
    9. **What should be improved?** Git provenance, live Supabase validation, frontend behavior tests, per-tab data loading, then claim/citation quality and evaluation.
    10. **What should be the next development milestone?** Complete and verify phase one against a newly created empty Supabase project, while preserving `.data`; after that, move to evaluated claim/citation verification.

    **Audit conclusion:** the local MVP has a real, test-covered backend workflow, but ProofTrail is not yet a connected Supabase deployment and is not the complete legal-reasoning or evidence-analysis platform described in the original master prompt. No source code or data was changed for this audit. Approval is needed before any implementation work after this report.
