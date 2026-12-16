export type StorageMode = "local-development" | "supabase";

export type Health = {
  status: string;
  storage_mode: StorageMode;
  configuration_error: string | null;
  legal_source_connectors: string[];
  ai_provider_configured: boolean;
  semantic_retrieval_configured: boolean;
  public_research_available: boolean;
  ocr_configured?: boolean;
  transcription_configured: boolean;
};

export type VerificationStatus = "Supported" | "Partially Supported" | "Unsupported" | "Contradicted" | "Unable to Verify";

export type CaseSummary = {
  id: string;
  title: string;
  facts: string;
  created_at: string;
  updated_at: string;
  documents_count: number;
  results_count: number;
  court: string | null;
  case_number: string | null;
  parties: string[];
  jurisdiction: string | null;
  filing_date: string | null;
  case_stage: string | null;
  external_references: string[];
};

export type TimelineEvent = {
  id: string;
  case_id: string;
  event_date: string;
  title: string;
  description: string;
  source_type: "manual" | "official" | "provider";
  source_url: string | null;
  source_label: string | null;
  observed_at: string;
  reminder_at: string | null;
  reminder_completed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type EvidenceSummary = {
  id: string;
  case_id: string;
  original_filename: string;
  media_type: string;
  file_size: number;
  sha256: string;
  metadata: Record<string, unknown>;
  extraction_status: "not_supported" | "pending" | "extracted" | "failed";
  extracted_text: string | null;
  created_at: string;
  updated_at: string;
};

export type EvidenceContextReview = {
  summary: string;
  summary_source_ids: string[];
  matched_details: { text: string; source_ids: string[] }[];
  conflicting_or_unclear_details: { text: string; source_ids: string[] }[];
  missing_context: string[];
  next_steps: string[];
  source_passages: ResearchPassage[];
  limitations: string[];
  provider: string;
  model: string;
  prompt_version: string;
};

export type PublicResearchResponse = {
  available: boolean;
  query: string;
  findings: { text: string; citations: { source_id: string; title: string; reference: string; excerpt: string; source_url: string }[] }[];
  limitations: string[];
  provider: string | null;
  model: string | null;
  daily_limit: number;
  remaining_today: number | null;
  reserved_cost_usd: number | null;
  message: string;
};

export type DocumentSummary = {
  id: string;
  case_id: string;
  original_filename: string;
  media_type: string;
  file_size: number;
  sha256: string;
  extraction_status: "extracted" | "failed";
  extraction_message: string | null;
  passage_count: number;
  created_at: string;
};

export type SourcePassage = {
  document_id: string;
  document_name: string;
  reference: string;
  text: string;
  retrieval_score: number;
};

export type VerificationResult = {
  id: string;
  case_id: string;
  claim_text: string;
  verification_status: VerificationStatus;
  explanation: string;
  scope_note: string;
  sources: SourcePassage[];
  citation_check: {
    submitted_citation: string;
    status: "found_in_uploaded_text" | "not_found_in_uploaded_text";
    explanation: string;
  } | null;
  created_at: string;
};

export type CaseDetail = CaseSummary & {
  documents: DocumentSummary[];
  verification_results: VerificationResult[];
};

export type LegalSearchResponse = {
  available: boolean;
  provider: string;
  query: string;
  found_count: number | null;
  results: { id: string; title: string; source: string; snippet: string; url: string }[];
  manual_search_url: string;
  message: string;
};

export type ResearchDocumentSummary = {
  id: string;
  provider: string;
  provider_document_id: string;
  title: string;
  court: string | null;
  case_number: string | null;
  citation: string | null;
  judgment_date: string | null;
  source_url: string;
  source_authority: string;
  completeness_status: string;
  retrieved_at: string;
  passage_count: number;
};

export type ResearchPassage = {
  id: string;
  reference: string;
  text: string;
  source_url: string;
  title: string;
  citation: string | null;
  court: string | null;
  judgment_date: string | null;
  retrieval_score: number | null;
};

export type AnalysisPoint = { text: string; source_ids: string[] };
export type AnalysisIssue = { issue: string; why_it_matters: string; source_ids: string[] };
export type CaseAnalysis = {
  summary: string;
  confirmed_facts: AnalysisPoint[];
  allegations_or_assumptions: AnalysisPoint[];
  missing_facts: AnalysisPoint[];
  legal_issues: AnalysisIssue[];
  arguments_for_claimant: AnalysisPoint[];
  arguments_for_respondent: AnalysisPoint[];
  unresolved_questions: AnalysisPoint[];
  citations: { source_id: string; supports: string }[];
  limitations: string[];
  source_references: ResearchPassage[];
  retrieval_mode: "hybrid" | "lexical_metadata";
  provider: string;
  model: string;
  used_fallback: boolean;
  prompt_version: string;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
};

export type ModelRunSummary = {
  id: string;
  task: "embedding" | "scenario_analysis";
  provider: string;
  model: string;
  prompt_version: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
  used_fallback: boolean;
  created_at: string;
};

export const CASE_TABS = [
  { id: "overview", label: "Overview", description: "Case summary" },
  { id: "timeline", label: "Timeline", description: "Court events and reminders" },
  { id: "documents", label: "Documents", description: "Uploaded sources" },
  { id: "evidence", label: "Evidence", description: "Media intake and review" },
  { id: "judgments", label: "Find judgments", description: "External research" },
  { id: "analysis", label: "Legal analysis", description: "Grounded reasoning" },
  { id: "verify", label: "Verify claim", description: "Source comparison" },
  { id: "history", label: "History", description: "Review trail" },
] as const;

export type CaseTab = (typeof CASE_TABS)[number]["id"];

export function isCaseTab(value: string | null): value is CaseTab {
  return CASE_TABS.some((tab) => tab.id === value);
}

export function formatDate(value: string): string {
  return new Intl.DateTimeFormat("en-IN", { dateStyle: "medium" }).format(new Date(value));
}

export function formatBytes(value: number): string {
  return value < 1_000_000 ? `${Math.max(1, Math.round(value / 1000))} KB` : `${(value / 1_000_000).toFixed(1)} MB`;
}

export function statusClass(value: VerificationStatus): string {
  if (value === "Supported") return "status status-supported";
  if (value === "Partially Supported") return "status status-partial";
  if (value === "Contradicted") return "status status-contradicted";
  if (value === "Unsupported") return "status status-unsupported";
  return "status status-unknown";
}
