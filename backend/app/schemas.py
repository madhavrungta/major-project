from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


VerificationStatus = Literal[
    "Supported",
    "Partially Supported",
    "Unsupported",
    "Contradicted",
    "Unable to Verify",
]


class CaseCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    facts: str = Field(default="", max_length=10_000)
    court: str | None = Field(default=None, max_length=200)
    case_number: str | None = Field(default=None, max_length=120)
    parties: list[str] = Field(default_factory=list, max_length=20)
    jurisdiction: str | None = Field(default=None, max_length=200)
    filing_date: date | None = None
    case_stage: str | None = Field(default=None, max_length=200)
    external_references: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Case title must contain at least two non-space characters.")
        return normalized

    @field_validator("facts")
    @classmethod
    def normalize_facts(cls, value: str) -> str:
        return value.strip()


class CaseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    facts: str | None = Field(default=None, max_length=10_000)
    court: str | None = Field(default=None, max_length=200)
    case_number: str | None = Field(default=None, max_length=120)
    parties: list[str] | None = Field(default=None, max_length=20)
    jurisdiction: str | None = Field(default=None, max_length=200)
    filing_date: date | None = None
    case_stage: str | None = Field(default=None, max_length=200)
    external_references: list[str] | None = Field(default=None, max_length=20)

    @field_validator("title")
    @classmethod
    def normalize_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Case title must contain at least two non-space characters.")
        return normalized

    @field_validator("facts")
    @classmethod
    def normalize_optional_facts(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def require_update_fields(self) -> "CaseUpdate":
        if not self.model_fields_set:
            raise ValueError("Provide a case title or facts update.")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Case title cannot be null.")
        if "facts" in self.model_fields_set and self.facts is None:
            raise ValueError("Case facts cannot be null.")
        for field in ("parties", "external_references"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Case {field.replace('_', ' ')} cannot be null.")
        return self


class CaseSummary(BaseModel):
    id: str
    title: str
    facts: str
    created_at: datetime
    updated_at: datetime
    documents_count: int
    results_count: int
    court: str | None = None
    case_number: str | None = None
    parties: list[str] = Field(default_factory=list)
    jurisdiction: str | None = None
    filing_date: date | None = None
    case_stage: str | None = None
    external_references: list[str] = Field(default_factory=list)


class DocumentSummary(BaseModel):
    id: str
    case_id: str
    original_filename: str
    media_type: str
    file_size: int
    sha256: str
    extraction_status: Literal["extracted", "failed"]
    extraction_message: str | None
    passage_count: int
    created_at: datetime


class SourcePassage(BaseModel):
    document_id: str
    document_name: str
    reference: str
    text: str
    retrieval_score: float


class CitationCheck(BaseModel):
    submitted_citation: str
    status: Literal["found_in_uploaded_text", "not_found_in_uploaded_text"]
    explanation: str


class VerificationResult(BaseModel):
    id: str
    case_id: str
    claim_text: str
    verification_status: VerificationStatus
    explanation: str
    scope_note: str
    sources: list[SourcePassage]
    citation_check: CitationCheck | None
    created_at: datetime


class CaseDetail(CaseSummary):
    documents: list[DocumentSummary]
    verification_results: list[VerificationResult]


class ClaimSubmission(BaseModel):
    claim_text: str = Field(min_length=8, max_length=5000)
    citation: str | None = Field(default=None, max_length=300)

    @field_validator("claim_text")
    @classmethod
    def normalize_claim_text(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 8:
            raise ValueError("Claim text must contain at least eight non-space characters.")
        return normalized

    @field_validator("citation")
    @classmethod
    def normalize_citation(cls, value: str | None) -> str | None:
        normalized = value.strip() if value else None
        return normalized or None


class LegalSearchResult(BaseModel):
    id: str
    title: str
    source: str
    snippet: str
    url: str


class LegalSearchResponse(BaseModel):
    available: bool
    provider: str
    query: str
    found_count: int | None
    results: list[LegalSearchResult]
    manual_search_url: str
    message: str


class ResearchPassage(BaseModel):
    id: str
    reference: str
    text: str
    source_url: str
    title: str
    citation: str | None = None
    court: str | None = None
    judgment_date: str | None = None
    retrieval_score: float | None = None


class ResearchDocumentSummary(BaseModel):
    id: str
    provider: str
    provider_document_id: str
    title: str
    court: str | None = None
    case_number: str | None = None
    citation: str | None = None
    judgment_date: str | None = None
    source_url: str
    source_authority: str
    completeness_status: str
    retrieved_at: datetime
    passage_count: int


class ResearchDocumentDetail(ResearchDocumentSummary):
    full_text: str
    passages: list[ResearchPassage]


class ResearchIngestResult(BaseModel):
    document: ResearchDocumentSummary
    already_saved: bool = False
    embedding_status: Literal["stored", "not_configured", "not_requested", "failed"]
    message: str


class ResearchDocumentIngestRequest(BaseModel):
    create_embeddings: bool = False


class ScenarioAnalysisRequest(BaseModel):
    scenario: str = Field(min_length=20, max_length=12_000)
    include_case_documents: bool = False
    max_sources: int = Field(default=8, ge=1, le=16)

    @field_validator("scenario")
    @classmethod
    def normalize_scenario(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 20:
            raise ValueError("Provide at least twenty non-space characters for analysis.")
        return normalized


class AnalysisPoint(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    source_ids: list[str] = Field(default_factory=list, max_length=8)


class AnalysisIssue(BaseModel):
    issue: str = Field(min_length=1, max_length=1000)
    why_it_matters: str = Field(min_length=1, max_length=2000)
    source_ids: list[str] = Field(default_factory=list, max_length=8)


class AnalysisCitation(BaseModel):
    source_id: str
    supports: str = Field(min_length=1, max_length=1200)


class CaseAnalysisContent(BaseModel):
    summary: str = Field(min_length=1, max_length=3000)
    confirmed_facts: list[AnalysisPoint] = Field(default_factory=list, max_length=24)
    allegations_or_assumptions: list[AnalysisPoint] = Field(default_factory=list, max_length=24)
    missing_facts: list[AnalysisPoint] = Field(default_factory=list, max_length=24)
    legal_issues: list[AnalysisIssue] = Field(default_factory=list, max_length=16)
    arguments_for_claimant: list[AnalysisPoint] = Field(default_factory=list, max_length=16)
    arguments_for_respondent: list[AnalysisPoint] = Field(default_factory=list, max_length=16)
    unresolved_questions: list[AnalysisPoint] = Field(default_factory=list, max_length=24)
    citations: list[AnalysisCitation] = Field(default_factory=list, max_length=32)
    limitations: list[str] = Field(default_factory=list, max_length=16)


class GroundedCaseAnalysis(CaseAnalysisContent):
    source_references: list[ResearchPassage] = Field(default_factory=list, max_length=16)
    retrieval_mode: Literal["hybrid", "lexical_metadata"]
    provider: str
    model: str
    used_fallback: bool = False
    prompt_version: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class ModelRunSummary(BaseModel):
    id: str
    task: Literal["embedding", "scenario_analysis"]
    provider: str
    model: str
    prompt_version: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    used_fallback: bool
    created_at: datetime


class TimelineEventCreate(BaseModel):
    event_date: date
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=10_000)
    source_type: Literal["manual", "official", "provider"] = "manual"
    source_url: str | None = Field(default=None, max_length=2000)
    source_label: str | None = Field(default=None, max_length=300)
    reminder_at: datetime | None = None

    @field_validator("title")
    @classmethod
    def normalize_timeline_title(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Timeline event title must contain at least two non-space characters.")
        return normalized

    @field_validator("source_url", "source_label")
    @classmethod
    def normalize_optional_source_field(cls, value: str | None) -> str | None:
        normalized = value.strip() if value else None
        return normalized or None

    @model_validator(mode="after")
    def require_provenance(self) -> "TimelineEventCreate":
        if self.source_type != "manual" and not self.source_url:
            raise ValueError("External timeline events need a source URL.")
        return self


class TimelineEventUpdate(BaseModel):
    event_date: date | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    source_type: Literal["manual", "official", "provider"] | None = None
    source_url: str | None = Field(default=None, max_length=2000)
    source_label: str | None = Field(default=None, max_length=300)
    reminder_at: datetime | None = None
    reminder_completed_at: datetime | None = None

    @field_validator("title")
    @classmethod
    def normalize_optional_timeline_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("Timeline event title must contain at least two non-space characters.")
        return normalized

    @field_validator("source_url", "source_label")
    @classmethod
    def normalize_optional_update_source_field(cls, value: str | None) -> str | None:
        normalized = value.strip() if value else None
        return normalized or None

    @model_validator(mode="after")
    def check_partial_provenance(self) -> "TimelineEventUpdate":
        if "source_type" in self.model_fields_set and self.source_type is None:
            raise ValueError("Timeline source type cannot be null.")
        if "source_type" in self.model_fields_set and self.source_type != "manual" and "source_url" in self.model_fields_set and not self.source_url:
            raise ValueError("External timeline events need a source URL.")
        return self


class TimelineEvent(BaseModel):
    id: str
    case_id: str
    event_date: date
    title: str
    description: str
    source_type: Literal["manual", "official", "provider"]
    source_url: str | None
    source_label: str | None
    observed_at: datetime
    reminder_at: datetime | None
    reminder_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EvidenceSummary(BaseModel):
    id: str
    case_id: str
    original_filename: str
    media_type: str
    file_size: int
    sha256: str
    metadata: dict[str, object] = Field(default_factory=dict)
    extraction_status: Literal["not_supported", "pending", "extracted", "failed"]
    extracted_text: str | None = None
    created_at: datetime
    updated_at: datetime


class EvidenceProcessRequest(BaseModel):
    consent_to_external_processing: bool = False


class EvidenceContextReviewRequest(BaseModel):
    consent_to_external_processing: bool = False
    question: str | None = Field(default=None, max_length=3000)


class EvidenceContextReview(BaseModel):
    summary: str
    summary_source_ids: list[str] = Field(default_factory=list)
    matched_details: list[dict[str, object]] = Field(default_factory=list)
    conflicting_or_unclear_details: list[dict[str, object]] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    source_passages: list[ResearchPassage] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provider: str
    model: str
    prompt_version: str


class EvidenceCustodyEvent(BaseModel):
    id: str
    evidence_id: str
    action: Literal["uploaded", "extracted", "reviewed", "downloaded", "exported"]
    detail: dict[str, object] = Field(default_factory=dict)
    occurred_at: datetime


class PublicConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=1000)


class PublicResearchRequest(BaseModel):
    question: str = Field(min_length=8, max_length=3000)
    conversation: list[PublicConversationTurn] = Field(default_factory=list, max_length=4)

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 8:
            raise ValueError("Enter a research question with at least eight characters.")
        return normalized


class PublicResearchCitation(BaseModel):
    source_id: str
    title: str
    reference: str
    excerpt: str
    source_url: str


class PublicResearchFinding(BaseModel):
    text: str
    citations: list[PublicResearchCitation] = Field(default_factory=list)


class PublicResearchResponse(BaseModel):
    available: bool
    query: str
    findings: list[PublicResearchFinding] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    daily_limit: int = 10
    remaining_today: int | None = None
    reserved_cost_usd: float | None = None
    message: str
