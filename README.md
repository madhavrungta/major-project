# ProofTrail

ProofTrail is an Indian legal research workspace with a public source-research entry point and a private advocate workspace for cases, timelines, documents, and evidence review.

## Phase One

- Create, view, edit, and delete cases.
- Sign in and create accounts with Supabase Auth when Supabase mode is enabled.
- Keep original documents in a private Supabase Storage bucket, or on disk in local-development mode.
- Enforce 15 MB upload limits, compute SHA-256 hashes, and extract PDF, DOCX, TXT, and Markdown text with page or paragraph references.
- Persist case, document, claim, citation-string, and review records in Supabase PostgreSQL with row-level security.
- Run a BM25 retrieval baseline against uploaded documents and preserve source passages with each review.
- Search Indian judgment records through an optional Indian Kanoon API connector. External results remain separate research leads and do not alter uploaded-document claim reviews.
- Fetch and save full judgment responses into an owner-scoped research library, preserving the provider response, extracted text, source metadata, and paragraph-aware passage references.
- Rank legal passages with lexical BM25-style scoring, legal query expansion, citation and metadata signals, plus optional vectors from an explicitly configured embedding endpoint.
- Evaluate retrieval with Recall@K, Precision@K, MRR, nDCG, citation retrieval accuracy, and source completeness. The included automated examples use synthetic text; they do not establish legal retrieval quality.

## Phase Two

- Run a source-grounded scenario analysis through a configurable OpenAI-compatible chat-completions endpoint. The application does not choose a provider or model by default.
- Validate the response against a structured analysis schema and reject model citations to source IDs that were not supplied in the retrieved context.
- Identify stated facts, allegations and assumptions, missing facts, issues, arguments for both sides, unresolved questions, and limitations.
- Include uploaded case documents only after the user opts in for that analysis. The scenario and selected passages are sent to the configured model endpoint.
- Record model, prompt version, fallback use, token counts, and optional cost estimates in a private Supabase usage table. Cost estimates remain blank unless input and output rates are configured.
- Support an explicitly configured fallback endpoint and show when it handled a request. The fallback is not enabled unless configured.

## Public research and advocate matter updates

- Public RAG is available at `/research` after the provider, source-terms, cost, quota migration, and private IP-hash-key gates are configured. It uses retrieved judgment passages only and removes findings without matching passage IDs.
- Public API calls are stateless on the backend, limited to 10 per UTC day project-wide and 2 per network address, reserve up to $0.20 estimated model cost per query, and reserve at most $1.00 estimated model cost per day. Indian Kanoon source charges are separate.
- Case records hold court, case number, parties, jurisdiction, filing date, stage, and external references. The timeline is manually entered, source-labeled, correctable with a saved revision trail, and supports reminders without push notifications.
- Evidence intake accepts common image/audio/video types, preserves originals, hashes SHA-256, logs custody and downloads, runs optional local image OCR, and supports explicitly consented configured speech transcription and case-context comparison.
- There is no validated AI-generated-media detector or C2PA signature verifier. Authenticity remains **not assessed**. A detected marker is not signature verification.
- Advocates can download a JSON audit manifest from the case overview; the manifest has metadata, hashes, and review/custody history but not original file bytes.

`Supported` means the submitted wording appears as the same word sequence in an uploaded passage (case, punctuation, and whitespace ignored). It does not mean the legal proposition is independently validated. Related keyword results are `Unable to Verify`. Citation-string presence does not prove that an authority exists.

## Supabase setup

Use a new, empty Supabase project for this setup. The CLI applies the SQL files in `supabase/migrations/` in order and tracks them in Supabase's migration history. Do not import the local `.data/` folder; it stays on this machine.

1. Create a project in the [Supabase Dashboard](https://supabase.com/dashboard). Save the database password in a password manager. The application does not need that password.
2. From the project root, install the project dependencies. The Supabase CLI is included as a development dependency. This repository already has `supabase/config.toml` and its two migrations, so do not initialize it again. If working from an older copy that has no config file, run `npx supabase init` and keep the existing `supabase/migrations/` directory and files.

   ```powershell
   npm install
   ```

3. Sign in to the CLI and link the new project. Find the project reference in the dashboard URL (`https://supabase.com/dashboard/project/<project-ref>`).

   ```powershell
   npx supabase login
   npx supabase link --project-ref <project-ref>
   ```

   The CLI may prompt for the database password when linking. Enter it in the prompt; do not put it in source code or share it in chat. Supabase CLI login uses a separate personal access token; run `npx supabase login` locally and do not paste that token into chat.
4. Preview the schema changes. Confirm the preview includes `0001_initial_schema.sql` through `0004_public_research_timeline_evidence.sql` before applying them to a new empty project.

   ```powershell
   npx supabase db push --dry-run
   ```

5. Apply the migrations to the empty project:

   ```powershell
   npx supabase db push
   ```

6. In **Connect** or **Settings → API Keys**, copy the project URL and its **publishable** key (often prefixed `sb_publishable_`). Copy `.env.example` to `.env`, then set these local values:

   ```dotenv
   APP_ENV=development
   PROOFTRAIL_STORAGE_MODE=supabase
   NEXT_PUBLIC_PROOFTRAIL_STORAGE_MODE=supabase
   NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
   NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
   NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
   SUPABASE_STORAGE_BUCKET=prooftrail-private
   PROOFTRAIL_CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
   ```

   Use the same URL and publishable key in the backend and frontend entries. `.env` is git-ignored. Never use a Supabase secret or service-role key in this app.
7. In Supabase **Authentication → URL Configuration**, allow email/password sign-in, set the Site URL to `http://localhost:3000`, and add `http://localhost:3000/auth/callback` as a redirect URL.
   Use `http://localhost:3000` consistently in VS Code and Chrome. `localhost` and `127.0.0.1` are different browser origins and do not share Supabase sign-in cookies or browser storage.
8. Restart the API and frontend using the commands below. Create an account, sign in, create a case, and upload a small text document. Confirm the case row is in the `cases` table and the file is in the private `prooftrail-private` Storage bucket. The app reports **Supabase connected** after sign-in and a successful case query.
9. To check account isolation, sign out, create or sign in with a second account, and confirm the first account's case does not appear. Opening the first account's direct case URL should also fail to return its data.

For a real deployment, configure email confirmation and SMTP before inviting users. Set `APP_ENV=production`, `PROOFTRAIL_STORAGE_MODE=supabase`, the exact deployed frontend origin in `PROOFTRAIL_CORS_ORIGINS`, and the deployed FastAPI URL plus `/api` in `NEXT_PUBLIC_API_BASE_URL`.

The API validates the user's Supabase access token with Supabase Auth and uses that same user token for database and Storage requests. PostgreSQL and Storage RLS policies enforce ownership. The backend does not use a service-role credential. This setup starts with an empty remote project; the existing local `.data/` files are not copied or modified.

## External judgment search and research library (optional)

The workspace can search Indian Kanoon for judgment leads when the backend has an `INDIANKANOON_API_TOKEN`. Create an API Services account with Indian Kanoon and place its token in the backend's `.env` or deployment secret store. The token is server-only; never use a `NEXT_PUBLIC_` variable for it. The manual search link remains available without a token.

The app sends only the query typed into **Find judgments** when the user explicitly clicks Search. It does not send case facts, uploaded documents, or claim text automatically. Saving a full judgment makes another provider request; embedding it can make additional model requests. Indian Kanoon's API is prepaid and usage-based, and its terms require conspicuous attribution when displaying results or using its data in retrieval. Check the current [API documentation](https://api.indiankanoon.org/documentation/), [terms](https://api.indiankanoon.org/terms/), and [pricing](https://api.indiankanoon.org/pricing/) before use. Search results are research leads, not legal verification. The separate uploaded-document claim review remains limited to files in the case.

## LLM and embedding provider (optional)

Phase Two is disabled until the project owner configures an OpenAI-compatible provider in the backend environment. Set `PROOFTRAIL_LLM_BASE_URL`, `PROOFTRAIL_LLM_API_KEY`, and `PROOFTRAIL_LLM_MODEL`. The base URL should be the API root that supports `/chat/completions` and JSON response mode. Add `PROOFTRAIL_LLM_EMBEDDING_MODEL` only if that provider also supports `/embeddings`. An optional fallback needs all three `PROOFTRAIL_LLM_FALLBACK_*` settings.

The project currently has no LLM provider key, embedding model, cost rates, or annotated legal benchmark configured. No provider is selected by default. Configure `PROOFTRAIL_LLM_INPUT_COST_PER_1K_USD` and `PROOFTRAIL_LLM_OUTPUT_COST_PER_1K_USD` using the provider's current prices if the UI should calculate estimated costs. A configured key may incur charges when a user starts analysis or explicitly asks for embeddings.

## Public research, case timelines, and media evidence

Migration `0004_public_research_timeline_evidence.sql` adds case metadata, owner-scoped timeline events and correction history, immutable evidence identity/hash fields, custody records, and database-enforced public request quotas. For the existing Supabase project where migrations `0001` through `0003` were run manually in the SQL Editor, run **only** the full contents of migration `0004` once in the SQL Editor. Do not run the earlier migration files again. The app does not apply migrations at startup.

Public research is served at `http://localhost:3000/research`. It is disabled until all of these server-side settings are valid: Supabase URL and publishable key; Indian Kanoon API token; primary LLM endpoint, key, and model; current model input/output prices; a private 32-byte random `PROOFTRAIL_PUBLIC_RESEARCH_HASH_KEY`; source terms confirmed; and public research enabled. The backend enforces 10 requests per UTC day across the project, 2 per address, an estimated $0.20 per request ceiling, and a $1.00 daily model-cost reservation cap. Source-provider charges are separate. The app does not call LLM fallback for public requests. These are conservative starting limits; provider billing can still differ from token-price estimates.

Generate the IP-hash key locally in PowerShell, then put its output in the backend-only `.env` value. Never use a `NEXT_PUBLIC_` prefix for it:

```powershell
[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
```

After checking current Indian Kanoon terms, attribution, API access, and billing, set `PROOFTRAIL_PUBLIC_SOURCE_TERMS_CONFIRMED=true` and `PROOFTRAIL_PUBLIC_RESEARCH_ENABLED=true`. Both remain false in `.env.example` so deployments cannot enable anonymous paid requests accidentally.

Timeline entries are manual; reminders are displayed in the case workspace but do not send email or push notifications. Evidence upload accepts JPG, PNG, WEBP, HEIC, WAV, MP3, M4A, MP4, and MOV up to 15 MB. Install the Python requirements for Pillow and pytesseract; image OCR also needs the Tesseract executable installed on the backend host. Video transcription needs FFmpeg. Audio/video are sent to the configured transcription model only after explicit confirmation. Contextual evidence review sends the selected case description and extracted evidence text to the LLM only after a separate confirmation. No validated AI-generated-media detector or C2PA signature verifier is included; authenticity stays **not assessed**.

## Run locally

Requirements: Node.js 20 or newer and Python 3.11 or newer.

From this directory, install frontend dependencies and create the local environment file:

```powershell
Copy-Item .env.example .env
npm install
```

Create the Python environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
```

Start the API in one terminal:

```powershell
.\.venv\Scripts\Activate.ps1
$env:PROOFTRAIL_STORAGE_MODE = "local-development"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```powershell
$env:PROOFTRAIL_STORAGE_MODE = "local-development"
$env:NEXT_PUBLIC_PROOFTRAIL_STORAGE_MODE = "local-development"
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Open `http://localhost:3000`; interactive API docs are at `http://localhost:8000/docs`.

## Local-development mode

Set the storage mode in both terminals: FastAPI uses `PROOFTRAIL_STORAGE_MODE`, while Next.js uses that same server variable plus `NEXT_PUBLIC_PROOFTRAIL_STORAGE_MODE` for browser-side auth behavior. In local mode Next.js skips Supabase session refresh and API bearer-token lookup; local case records and files do not depend on a live Supabase project. The public Supabase URL and publishable key can remain in `.env` for Supabase runs. To use Supabase instead, start both processes in fresh terminals without the local overrides and set both storage-mode variables to `supabase` in `.env`.

Local mode uses JSON metadata and files under `.data/`. It has no authentication or multi-user isolation; keep it on a trusted machine and do not use it for confidential client materials. `.data/`, `.env`, `.env.local`, `.venv/`, and `node_modules/` are git-ignored.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm run lint
npm run build
npm audit
```

The test suite exercises local workflows and mocks Supabase Auth, PostgREST, and Storage requests. A live Supabase project is still needed to apply the migrations and confirm project-specific auth, email, CORS, and Storage settings.

## Remaining work and limits

Migration 0004 must still be applied to the user's Supabase project and verified with an authenticated account. Public research stays disabled until its provider, source-terms, cost, and secret-key settings are complete. No court docket feed, validated AI-generated-media detector, cryptographic C2PA verifier, lawyer-reviewed benchmark, automated legal-status check, alert service, backup plan, operational monitor, or retention policy is configured. The audit export is a JSON manifest of records and hashes; original file bytes are not included.
