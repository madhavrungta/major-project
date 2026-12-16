# ProofTrail product roadmap and implementation status

## Product shape

ProofTrail has two entry points backed by shared source and evidence services:

1. **Public research** at `/research` for unauthenticated legal search and source-grounded question answering.
2. **Advocate workspace** for authenticated case records, manually maintained court timelines, source research, and private evidence review.

Public requests are stateless on the server. A short conversation is kept in browser memory and is sent with follow-up questions. The public route never reads advocate case tables.

## Phase 0 - Provider and environment stability

**Implemented in code.** Local JSON mode and Supabase mode remain explicit. Provider errors avoid exposing credentials or upstream response bodies. The Indian Kanoon adapter identifies HTTP 401/402/403/429 and other HTTP failures. Model and search credentials stay in backend environment settings.

Live Supabase Auth, PostgREST, Storage, confirmation emails, RLS, and upload behavior still depend on the configured Supabase project and must be verified after migration 0004 is applied. Credentials posted in old screenshots or chat should be rotated.

## Phase 1 - Public legal research MVP

**Implemented behind administrator configuration.** The `/research` screen submits an anonymous question to a separate FastAPI endpoint. The endpoint retrieves Indian Kanoon judgments, extracts a bounded set of passages, ranks them, and asks the configured primary model for findings tied to exact passage IDs. Findings without valid retrieved-source IDs are discarded. Public case access, public conversation persistence, and private case retrieval are not present.

The database quota in migration 0004 caps public calls at 10 per UTC day for the project and 2 per network address. It reserves estimated model cost using configured token prices, with an application maximum of $0.20 per request and $1.00 per UTC day. Output is capped at 1,200 tokens, public calls do not use the fallback model, and public sessions are not retained on the server. Provider billing may differ from estimates; Indian Kanoon source charges are separate from the LLM budget.

**Not enabled by default.** An administrator must configure the server-only Indian Kanoon and primary LLM credentials, current input/output token prices, a private IP-hash key, verify source-provider terms and attribution, then set `PROOFTRAIL_PUBLIC_SOURCE_TERMS_CONFIRMED=true` and `PROOFTRAIL_PUBLIC_RESEARCH_ENABLED=true`. The database quota migration must be applied. Public research is unavailable if any gate is missing.

## Phase 2 - Advocate matter and court timeline

**Implemented for manual entry.** Case records now include court, case number, parties, jurisdiction, filing date, current stage, and external references. Owner-scoped timeline events preserve source labels/URLs, observed dates, reminders, and correction snapshots. The UI permits correcting events and reviewing prior versions. Reminders are due dates shown in the workspace; there is no email or push notification service. No docket event is fabricated and no official court-feed connector is configured.

## Phase 3 - Evidence intake and contextual review

**Implemented for private uploads and supported extraction paths.** Advocates can upload JPG, PNG, WEBP, HEIC, WAV, MP3, M4A, MP4, and MOV files up to 15 MB. The backend preserves the original object, records SHA-256 and upload metadata, logs custody actions, and returns the original through an owner-checked endpoint. Migration 0004 makes identity/hash fields immutable in PostgreSQL and removes Storage object update permission for the private bucket.

Images expose dimensions and selected EXIF values when Pillow can read them. Local OCR uses Tesseract when its Python package and server executable are installed. Audio transcription uses the configured OpenAI-compatible endpoint only after a browser confirmation; video audio extraction requires FFmpeg and the same explicit transcription consent. Extracted text can be compared with the saved case description through the configured LLM only after a separate confirmation. Findings must cite selected passages and are stored in the owner's evidence-analysis history.

**Not implemented and not claimed:** there is no validated AI-generated-media detector and no cryptographic C2PA signature verifier. A detected `c2pa` marker is only a marker. The UI reports authenticity as **not assessed**; no media can be labelled real or AI-generated. OCR, transcription, metadata, and contextual matches have limitations and require human review.

## Phase 4 - Evaluation and production release

**Implemented controls:** owner-scoped Supabase policies for timeline and custody data, append-only timeline revisions and custody entries, original evidence identity protection, request/file bounds, explicit LLM consent for private evidence, provider usage records for contextual analysis, and a database-backed public request/cost reservation cap.

**Still required before production release:** apply and verify migration 0004 against the target Supabase project; run cross-account isolation and workflow checks; build lawyer-reviewed retrieval and evidence datasets; measure citation accuracy, extraction quality, and detector false positives after selecting a detector; add backups, operational monitoring, alerting, incident handling, retention/deletion policy, audit export, and account recovery; verify Indian Kanoon data rights and current charges; select an official court-data provider; and select/validate OCR, C2PA, and media authenticity providers. No legal quality or production-readiness claim should be made before those gates pass.

## Provider and privacy boundaries

- Public data may be sent to the configured legal source and primary model after the administrator enables public research. Only bounded public passages and the public browser conversation are sent. No advocate case data is queried.
- Advocate case text and extracted evidence are never sent to an LLM automatically. Contextual evidence review requires a user confirmation and uses the server-configured provider; uploaded audio/video transcription has its own confirmation.
- Public legal findings cite passage IDs from the current retrieval. Saved advocate analyses remain owner-scoped through Supabase RLS.
- Direct per-user ChatGPT/Gemini account login and arbitrary user model keys are not supported. Providers are configured by the project operator, with keys kept in backend environment settings.
- Timeline events are manual unless a verified source and URL are recorded. They do not claim to reflect a live docket.
