"use client";

import Image from "next/image";
import Link from "next/link";
import { FormEvent, ReactNode, Suspense, useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";

import { useWorkspaceAccess, WorkspaceFooter, WorkspaceHeader, WorkspaceNotice } from "@/components/workspace-shell";
import { apiRequest } from "@/lib/api";
import { AnalysisPoint, CASE_TABS, CaseAnalysis, CaseDetail, CaseTab, DocumentSummary, formatBytes, formatDate, isCaseTab, LegalSearchResponse, ModelRunSummary, ResearchDocumentSummary, statusClass, VerificationResult } from "@/lib/prooftrail-types";

export default function CasePage() {
  return <Suspense fallback={<main className="app-shell"><div className="loading-panel"><span className="spinner" /> Opening case…</div></main>}><CaseWorkspace /></Suspense>;
}

function CaseWorkspace() {
  const params = useParams<{ caseId: string }>();
  const caseId = params.caseId;
  const router = useRouter();
  const searchParams = useSearchParams();
  const access = useWorkspaceAccess();
  const { ready: accessReady, error: accessError, markConnected } = access;
  const rawTab = searchParams.get("tab");
  const selectedTab: CaseTab = isCaseTab(rawTab) ? rawTab : "overview";
  const [caseDetail, setCaseDetail] = useState<CaseDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [documentText, setDocumentText] = useState<{ id: string; text: string } | null>(null);
  const [loadingDocumentId, setLoadingDocumentId] = useState("");
  const [legalQuery, setLegalQuery] = useState("");
  const [legalResults, setLegalResults] = useState<LegalSearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [researchLibrary, setResearchLibrary] = useState<ResearchDocumentSummary[]>([]);
  const [loadingLibrary, setLoadingLibrary] = useState(false);
  const [embeddingOnIngest, setEmbeddingOnIngest] = useState(false);
  const [ingestingId, setIngestingId] = useState("");
  const [legalMessage, setLegalMessage] = useState("");
  const [analysis, setAnalysis] = useState<CaseAnalysis | null>(null);
  const [analysisWorking, setAnalysisWorking] = useState(false);
  const [modelRuns, setModelRuns] = useState<ModelRunSummary[]>([]);
  const [lastReview, setLastReview] = useState<VerificationResult | null>(null);

  useEffect(() => {
    if (rawTab && !isCaseTab(rawTab)) router.replace(`/cases/${caseId}?tab=overview`);
  }, [caseId, rawTab, router]);

  useEffect(() => {
    if (!accessReady || selectedTab !== "judgments" || access.health?.storage_mode !== "supabase") return;
    let current = true;
    setLoadingLibrary(true);
    void apiRequest<ResearchDocumentSummary[]>("/legal/library")
      .then((items) => { if (current) setResearchLibrary(items); })
      .catch((loadError: unknown) => { if (current) setError(loadError instanceof Error ? loadError.message : "The research library could not be loaded."); })
      .finally(() => { if (current) setLoadingLibrary(false); });
    return () => { current = false; };
  }, [accessReady, access.health?.storage_mode, selectedTab]);

  useEffect(() => {
    if (!accessReady || selectedTab !== "analysis" || access.health?.storage_mode !== "supabase") return;
    let current = true;
    void apiRequest<ModelRunSummary[]>("/usage")
      .then((items) => { if (current) setModelRuns(items); })
      .catch((loadError: unknown) => { if (current) setError(loadError instanceof Error ? loadError.message : "Usage history could not be loaded."); });
    return () => { current = false; };
  }, [accessReady, access.health?.storage_mode, selectedTab]);

  useEffect(() => {
    if (!accessReady) return;
    let current = true;
    async function loadCase() {
      if (accessError) {
        setError(accessError);
        setLoading(false);
        return;
      }
      setLoading(true);
      setError("");
      try {
        const result = await apiRequest<CaseDetail>(`/cases/${caseId}`);
        if (current) {
          setCaseDetail(result);
          markConnected();
        }
      } catch (loadError) {
        if (current) setError(loadError instanceof Error ? loadError.message : "The case could not be loaded.");
      } finally {
        if (current) setLoading(false);
      }
    }
    void loadCase();
    return () => { current = false; };
  }, [caseId, accessReady, accessError, markConnected]);

  async function reloadCase() {
    const updated = await apiRequest<CaseDetail>(`/cases/${caseId}`);
    setCaseDetail(updated);
    markConnected();
    return updated;
  }

  async function saveCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!caseDetail) return;
    setWorking(true);
    setError("");
    const values = new FormData(event.currentTarget);
    try {
      await apiRequest(`/cases/${caseId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: values.get("title"), facts: values.get("facts") }),
      });
      await reloadCase();
      setEditing(false);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "The case could not be updated.");
    } finally {
      setWorking(false);
    }
  }

  async function deleteCase() {
    if (!caseDetail || !window.confirm(`Delete “${caseDetail.title}” and its stored documents?`)) return;
    setWorking(true);
    setError("");
    try {
      const result = await apiRequest<{ storage_cleanup_pending: boolean }>(`/cases/${caseId}`, { method: "DELETE" });
      if (result.storage_cleanup_pending) sessionStorage.setItem("prooftrail-notice", "The case was deleted, but some private files need storage cleanup.");
      router.replace("/");
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "The case could not be deleted.");
    } finally {
      setWorking(false);
    }
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorking(true);
    setError("");
    const form = event.currentTarget;
    try {
      await apiRequest<DocumentSummary>(`/cases/${caseId}/documents`, { method: "POST", body: new FormData(form) });
      form.reset();
      await reloadCase();
    } catch (uploadError) {
      setError(uploadError instanceof Error ? uploadError.message : "The document could not be uploaded.");
    } finally {
      setWorking(false);
    }
  }

  async function toggleDocument(document: DocumentSummary) {
    if (documentText?.id === document.id) {
      setDocumentText(null);
      return;
    }
    setLoadingDocumentId(document.id);
    setError("");
    try {
      const content = await apiRequest<{ text: string }>(`/cases/${caseId}/documents/${document.id}/text`);
      setDocumentText({ id: document.id, text: content.text });
    } catch (documentError) {
      setError(documentError instanceof Error ? documentError.message : "The extracted text could not be opened.");
    } finally {
      setLoadingDocumentId("");
    }
  }

  async function searchJudgments(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const query = legalQuery.trim();
    if (query.length < 2) return;
    setSearching(true);
    setError("");
    setLegalMessage("");
    setLegalResults(null);
    try {
      const results = await apiRequest<LegalSearchResponse>(`/legal/search?query=${encodeURIComponent(query)}`);
      setLegalResults(results);
    } catch (searchError) {
      setError(searchError instanceof Error ? searchError.message : "Judgment search could not be completed.");
    } finally {
      setSearching(false);
    }
  }

  async function ingestJudgment(documentId: string) {
    setIngestingId(documentId);
    setError("");
    setLegalMessage("");
    try {
      const result = await apiRequest<{ document: ResearchDocumentSummary; already_saved: boolean; message: string }>(`/legal/judgments/${documentId}/ingest`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ create_embeddings: embeddingOnIngest }),
      });
      setLegalMessage(result.message);
      if (!result.already_saved) setResearchLibrary((items) => [result.document, ...items.filter((item) => item.id !== result.document.id)]);
    } catch (ingestError) {
      setError(ingestError instanceof Error ? ingestError.message : "The judgment could not be saved.");
    } finally {
      setIngestingId("");
    }
  }

  async function analyzeScenario(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setAnalysisWorking(true);
    setAnalysis(null);
    setError("");
    try {
      const result = await apiRequest<CaseAnalysis>(`/cases/${caseId}/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenario: values.get("scenario"),
          include_case_documents: values.get("include_case_documents") === "on",
          max_sources: 8,
        }),
      });
      setAnalysis(result);
      markConnected();
      try {
        setModelRuns(await apiRequest<ModelRunSummary[]>("/usage"));
      } catch {
        setError("Analysis completed, but its usage history could not be refreshed.");
      }
    } catch (analysisError) {
      setError(analysisError instanceof Error ? analysisError.message : "The scenario could not be analyzed.");
    } finally {
      setAnalysisWorking(false);
    }
  }

  async function submitClaim(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorking(true);
    setError("");
    const form = event.currentTarget;
    const values = new FormData(form);
    const citation = String(values.get("citation") ?? "").trim();
    try {
      const result = await apiRequest<VerificationResult>(`/cases/${caseId}/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ claim_text: values.get("claim_text"), citation: citation || null }),
      });
      form.reset();
      setLastReview(result);
      await reloadCase();
    } catch (reviewError) {
      setError(reviewError instanceof Error ? reviewError.message : "The claim could not be reviewed.");
    } finally {
      setWorking(false);
    }
  }

  const mode = access.health?.storage_mode ?? "local-development";

  return (
    <main className="app-shell">
      <WorkspaceHeader access={access} />
      <WorkspaceNotice mode={mode} />
      {error && <div className="alert" role="alert"><strong>Could not complete that action.</strong><span>{error}</span></div>}
      {loading || !access.ready ? (
        <div className="loading-panel case-loading"><span className="spinner" /> Loading case workspace…</div>
      ) : caseDetail ? (
        <>
          <div className="case-breadcrumb"><Link href="/">All cases</Link><span aria-hidden="true">/</span><span>{caseDetail.title}</span></div>
          <header className="case-header">
            <div className="case-header-main"><p className="eyebrow">CASE WORKSPACE <span>·</span> OPENED {formatDate(caseDetail.created_at).toUpperCase()}</p><h1>{caseDetail.title}</h1><p className="case-header-subtitle">{caseDetail.facts.trim() || "A private workspace for source documents and legal research."}</p></div>
            <div className="case-actions"><span className="case-code">CASE / {caseDetail.id.slice(0, 8).toUpperCase()}</span><button className="text-button" type="button" onClick={() => setEditing((value) => !value)}>{editing ? "Cancel edit" : "Edit case"}</button><button className="text-button danger-link" type="button" onClick={() => void deleteCase()} disabled={working}>Delete</button></div>
          </header>
          {editing && (
            <form className="edit-case-form form-stack" onSubmit={saveCase}>
              <label htmlFor="edit-case-title">Case name</label><input id="edit-case-title" name="title" minLength={2} maxLength={160} defaultValue={caseDetail.title} required />
              <label htmlFor="edit-case-facts">Facts or research question</label><textarea id="edit-case-facts" name="facts" rows={4} maxLength={10000} defaultValue={caseDetail.facts} />
              <div className="inline-actions"><button className="button button-dark" type="submit" disabled={working}>{working ? "Saving…" : "Save changes"}</button></div>
            </form>
          )}

          <nav className="case-tabs" aria-label="Case sections">
            {CASE_TABS.map((tab) => (
              <Link key={tab.id} className={`case-tab ${selectedTab === tab.id ? "case-tab-active" : ""}`} href={`/cases/${caseId}?tab=${tab.id}`} scroll={false} aria-current={selectedTab === tab.id ? "page" : undefined}>
                <span>{tab.label}</span><small>{tab.description}</small>
              </Link>
            ))}
          </nav>

          <section className="case-panel" aria-labelledby="active-panel-title">
            {selectedTab === "overview" && <OverviewPanel detail={caseDetail} caseId={caseId} />}
            {selectedTab === "documents" && <DocumentsPanel detail={caseDetail} mode={mode} working={working} documentText={documentText} loadingDocumentId={loadingDocumentId} onUpload={uploadDocument} onToggleDocument={toggleDocument} />}
            {selectedTab === "judgments" && <JudgmentsPanel detail={caseDetail} mode={mode} configured={access.health?.legal_source_connectors.includes("Indian Kanoon") ?? false} semanticConfigured={access.health?.semantic_retrieval_configured ?? false} query={legalQuery} results={legalResults} searching={searching} library={researchLibrary} loadingLibrary={loadingLibrary} embeddingOnIngest={embeddingOnIngest} ingestingId={ingestingId} legalMessage={legalMessage} onEmbeddingChange={setEmbeddingOnIngest} onIngest={ingestJudgment} onQuery={setLegalQuery} onSearch={searchJudgments} />}
            {selectedTab === "analysis" && <AnalysisPanel detail={caseDetail} configured={access.health?.ai_provider_configured ?? false} semanticConfigured={access.health?.semantic_retrieval_configured ?? false} working={analysisWorking} result={analysis} usage={modelRuns} onSubmit={analyzeScenario} />}
            {selectedTab === "verify" && <VerifyPanel detail={caseDetail} working={working} lastReview={lastReview} onSubmit={submitClaim} />}
            {selectedTab === "history" && <HistoryPanel detail={caseDetail} />}
          </section>
        </>
      ) : (
        <div className="empty-state case-not-found"><span className="empty-state-mark" aria-hidden="true">!</span><div><h2>Case unavailable</h2><p>{error || "This case could not be found or is not available to your account."}</p></div><Link className="button button-dark" href="/">Return to cases</Link></div>
      )}
      <WorkspaceFooter mode={mode} />
    </main>
  );
}

function PanelHeading({ eyebrow, title, description, aside, id = "active-panel-title" }: { eyebrow: string; title: string; description: string; aside?: ReactNode; id?: string }) {
  return <div className="panel-heading"><div><p className="eyebrow">{eyebrow}</p><h2 id={id}>{title}</h2><p>{description}</p></div>{aside}</div>;
}

function OverviewPanel({ detail, caseId }: { detail: CaseDetail; caseId: string }) {
  const latest = [...detail.verification_results].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  return (
    <>
      <PanelHeading eyebrow="CASE OVERVIEW" title="A clear view of the work." description="Case notes, source material, and review activity are kept together here." />
      {detail.facts.trim() ? <section className="facts-card"><span className="section-index">01</span><div><span className="form-kicker">FACTS / RESEARCH QUESTION</span><p>{detail.facts}</p></div></section> : <div className="inline-empty">Add a short case description with <strong>Edit case</strong> to keep the important context close.</div>}
      <div className="overview-stats">
        <Link href={`/cases/${caseId}?tab=documents`} className="stat-card"><span className="stat-label">SOURCE DOCUMENTS</span><strong>{detail.documents.length}</strong><span>{detail.documents.length === 1 ? "document" : "documents"} attached <span aria-hidden="true">↗</span></span></Link>
        <Link href={`/cases/${caseId}?tab=history`} className="stat-card"><span className="stat-label">CLAIM REVIEWS</span><strong>{detail.verification_results.length}</strong><span>{detail.verification_results.length === 1 ? "review" : "reviews"} recorded <span aria-hidden="true">↗</span></span></Link>
        <div className="stat-card"><span className="stat-label">LAST UPDATED</span><strong className="stat-date">{formatDate(detail.updated_at)}</strong><span>Case record</span></div>
      </div>
      <section className="overview-latest">
        <div className="section-heading"><div><span className="section-index">02</span><h3>Latest review</h3></div><Link className="text-link" href={`/cases/${caseId}?tab=history`}>Open history ↗</Link></div>
        {latest ? <div className="latest-review"><span className={statusClass(latest.verification_status)}>{latest.verification_status}</span><h4>{latest.claim_text}</h4><p>{latest.explanation}</p></div> : <p className="empty-inline">No claim reviews yet. Upload source material, then compare a claim against the extracted text.</p>}
      </section>
      <div className="next-step"><span className="section-index">NEXT STEP</span><div><strong>Build from the source.</strong><p>Upload a document before reviewing claims so every result can point back to supplied text.</p></div><Link className="button button-dark" href={`/cases/${caseId}?tab=documents`}>View documents <span aria-hidden="true">↗</span></Link></div>
    </>
  );
}

function DocumentsPanel({ detail, mode, working, documentText, loadingDocumentId, onUpload, onToggleDocument }: { detail: CaseDetail; mode: "local-development" | "supabase"; working: boolean; documentText: { id: string; text: string } | null; loadingDocumentId: string; onUpload: (event: FormEvent<HTMLFormElement>) => void; onToggleDocument: (document: DocumentSummary) => void }) {
  return (
    <>
      <PanelHeading eyebrow="SOURCE MATERIAL" title="Documents" description="Upload judgments, statutes, or case files. Extracted text is used only for this case’s claim reviews." aside={<span className="count-pill">{detail.documents.length}</span>} />
      <p className="privacy-note">{mode === "supabase" ? "Original files are stored in your private Supabase bucket." : "Original files are stored on this machine in local development mode."} Each file is hashed with SHA-256.</p>
      <form className="upload-form" onSubmit={onUpload}>
        <label className="file-picker"><span className="upload-symbol" aria-hidden="true">↑</span><span><strong>Choose a document</strong><small>PDF, DOCX, TXT, or Markdown · up to 15 MB</small></span><input name="file" type="file" accept=".pdf,.docx,.txt,.md" required /></label>
        <button className="button button-dark" type="submit" disabled={working}>{working ? "Uploading…" : "Upload document"}<span aria-hidden="true">↗</span></button>
      </form>
      {detail.documents.length === 0 ? <div className="empty-state compact-empty"><span className="empty-state-mark" aria-hidden="true">D</span><div><h3>No documents yet.</h3><p>Upload a supported file to create a verifiable text source for this case.</p></div></div> : (
        <div className="document-list">
          {detail.documents.map((document) => <article className="document-row" key={document.id}>
            <span className="file-badge">{document.original_filename.split(".").pop()?.toUpperCase()}</span>
            <div className="document-info"><strong>{document.original_filename}</strong><span>{formatBytes(document.file_size)} · SHA-256 {document.sha256.slice(0, 12)}…</span>{document.extraction_status === "failed" ? <span className="extract-error">Text extraction failed: {document.extraction_message}</span> : <span className="extract-ok">Text extracted · {document.passage_count} passages</span>}</div>
            {document.extraction_status === "extracted" && <button className="text-button" type="button" onClick={() => onToggleDocument(document)} disabled={loadingDocumentId === document.id}>{loadingDocumentId === document.id ? "Opening…" : documentText?.id === document.id ? "Hide text" : "Read text"}</button>}
            {documentText?.id === document.id && <pre className="document-preview">{documentText.text}</pre>}
          </article>)}
        </div>
      )}
    </>
  );
}

function JudgmentsPanel({ detail, mode, configured, semanticConfigured, query, results, searching, library, loadingLibrary, embeddingOnIngest, ingestingId, legalMessage, onEmbeddingChange, onIngest, onQuery, onSearch }: { detail: CaseDetail; mode: "local-development" | "supabase"; configured: boolean; semanticConfigured: boolean; query: string; results: LegalSearchResponse | null; searching: boolean; library: ResearchDocumentSummary[]; loadingLibrary: boolean; embeddingOnIngest: boolean; ingestingId: string; legalMessage: string; onEmbeddingChange: (value: boolean) => void; onIngest: (documentId: string) => void; onQuery: (value: string) => void; onSearch: (event: FormEvent<HTMLFormElement>) => void }) {
  const manualUrl = results?.manual_search_url ?? ("https://indiankanoon.org/search/?formInput=" + encodeURIComponent(query || "defamation"));
  return (
    <>
      <PanelHeading eyebrow="EXTERNAL RESEARCH" title="Find judgments" description="Search Indian judgment records by legal issue or keywords. These results are research leads, separate from uploaded-source claim reviews." aside={<span className="method-chip">{configured ? "CONNECTOR READY" : "OPTIONAL CONNECTOR"}</span>} />
      <p className="privacy-note">Only the search text below is sent when you submit. Case facts, documents, and claim text are not sent automatically.</p>
      <form className="legal-search-form form-stack" onSubmit={onSearch}>
        <label htmlFor="legal-search-query">Issue or search terms</label>
        <textarea id="legal-search-query" value={query} onChange={(event) => onQuery(event.target.value)} rows={3} maxLength={300} placeholder="e.g. defamation, criminal defamation, Section 356 BNS" required />
        <div className="legal-search-actions">
          {detail.facts.trim() && <button className="text-button" type="button" onClick={() => onQuery(detail.facts.slice(0, 300))}>Use case facts as query</button>}
          <button className="button button-dark" type="submit" disabled={searching || query.trim().length < 2}>{searching ? "Searching judgments..." : "Search judgments"}<span aria-hidden="true">↗</span></button>
        </div>
      </form>
      {configured && <div className="provider-cost-note"><strong>Usage note</strong><span>Indian Kanoon currently lists ₹0.50 per search and ₹0.20 per full document request. Prices can change; each “Save full judgment” action makes a document request. <a href="https://api.indiankanoon.org/pricing/" target="_blank" rel="noreferrer">Check current pricing</a>.</span></div>}
      {configured && mode === "supabase" && semanticConfigured && <label className="embedding-option"><input type="checkbox" checked={embeddingOnIngest} onChange={(event) => onEmbeddingChange(event.target.checked)} /><span><strong>Also create semantic vectors</strong><small>Uses the configured embedding model and may incur provider charges. Leave unchecked for lexical and metadata retrieval.</small></span></label>}
      {configured && mode === "supabase" && !semanticConfigured && <div className="inline-empty">Semantic vector generation is not configured; saved judgments will use lexical, citation, and metadata retrieval.</div>}
      {mode !== "supabase" && <div className="inline-empty">Saving research documents needs Supabase and migration 0003. Search results remain openable without saving.</div>}
      {!configured && <div className="inline-empty">The Indian Kanoon API connector is not configured. You can still search its public site manually below.</div>}
      {results && <div className="legal-search-results" aria-live="polite">
        <div className="legal-search-summary"><strong>{results.available ? String(results.found_count ?? results.results.length) + " results found" : "External search is not configured"}</strong><span>{results.message}</span></div>
        {!results.available && <a className="manual-search-link" href={manualUrl} target="_blank" rel="noreferrer">Search “{results.query}” on Indian Kanoon ↗</a>}
        {results.results.length > 0 && <>
          <a className="provider-attribution" href="https://indiankanoon.org/" target="_blank" rel="noreferrer" aria-label="Powered by Indian Kanoon"><Image src="https://api.indiankanoon.org/static/pics/ikanoon6_powered_transparent.png" alt="Powered by Indian Kanoon" fill sizes="160px" /></a>
          <div className="legal-result-list">{results.results.map((item) => {
            const saved = library.some((entry) => entry.provider_document_id === item.id);
            return <article className="legal-result" key={item.id}>
              <div><span>{item.source}</span><a href={item.url} target="_blank" rel="noreferrer">Open judgment ↗</a></div>
              <h3><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></h3>
              {item.snippet && <p>{item.snippet}</p>}
              {mode === "supabase" && <button className="button button-outline legal-ingest-button" type="button" disabled={ingestingId === item.id || saved} onClick={() => onIngest(item.id)}>{saved ? "Saved to research library" : ingestingId === item.id ? "Fetching full judgment..." : "Save full judgment"}</button>}
            </article>;
          })}</div>
        </>}
        {results.available && results.results.length === 0 && <a className="manual-search-link" href={manualUrl} target="_blank" rel="noreferrer">Open manual Indian Kanoon search ↗</a>}
      </div>}
      {legalMessage && <div className="success-note" role="status">{legalMessage}</div>}
      {mode === "supabase" && <section className="research-library">
        <div className="section-heading"><div><span className="section-index">RESEARCH LIBRARY</span><h3>Saved judgments</h3></div><span className="count-pill">{library.length}</span></div>
        {loadingLibrary ? <p className="empty-inline">Loading your private library...</p> : library.length === 0 ? <p className="empty-inline">No judgments saved yet. Search, review the lead, then save a full judgment when needed.</p> : <div className="library-list">{library.map((item) => <article className="library-row" key={item.id}><div><strong>{item.title}</strong><span>{[item.court, item.citation, item.judgment_date].filter(Boolean).join(" · ") || item.source_authority}</span><small>{item.passage_count} paragraph-aware passages · full text retrieved; completeness not independently verified</small></div><a href={item.source_url} target="_blank" rel="noreferrer">Source ↗</a></article>)}</div>}
      </section>}
      {!results && <a className="manual-search-link" href={manualUrl} target="_blank" rel="noreferrer">Open manual Indian Kanoon search ↗</a>}
    </>
  );
}

function AnalysisPanel({ detail, configured, semanticConfigured, working, result, usage, onSubmit }: { detail: CaseDetail; configured: boolean; semanticConfigured: boolean; working: boolean; result: CaseAnalysis | null; usage: ModelRunSummary[]; onSubmit: (event: FormEvent<HTMLFormElement>) => void }) {
  return (
    <>
      <PanelHeading eyebrow="RETRIEVAL-GROUNDED REASONING" title="Legal analysis" description="Review the scenario against judgments saved in your private library. Uploaded case documents are included only when you explicitly opt in." aside={<span className="method-chip">{result ? result.retrieval_mode === "hybrid" ? "HYBRID RETRIEVAL" : "LEXICAL + METADATA" : semanticConfigured ? "SEMANTIC READY" : "LEXICAL + METADATA"}</span>} />
      {!configured && <div className="inline-empty"><strong>LLM provider setup is required.</strong><p>Set <strong>PROOFTRAIL_LLM_BASE_URL</strong>, <strong>PROOFTRAIL_LLM_API_KEY</strong>, and <strong>PROOFTRAIL_LLM_MODEL</strong> in the backend environment. Add an embedding model separately to enable semantic retrieval. No model or paid provider has been selected by the app.</p></div>}
      <div className="provider-cost-note"><strong>Before you run analysis</strong><span>The scenario and selected source passages will be sent to the LLM endpoint configured by the project owner. The endpoint may charge for use. No provider cost estimate is shown unless its per-1K-token rates are configured.</span></div>
      <form className="analysis-form form-stack" onSubmit={onSubmit}>
        <label htmlFor="analysis-scenario">Scenario or legal question</label>
        <textarea id="analysis-scenario" name="scenario" rows={7} minLength={20} maxLength={12000} defaultValue={detail.facts} placeholder="Describe the facts, allegations, and legal question to assess..." required />
        <label className="embedding-option"><input name="include_case_documents" type="checkbox" /><span><strong>Include this case&apos;s uploaded documents</strong><small>Opting in sends retrieved document passages to the configured LLM endpoint with this analysis.</small></span></label>
        <button className="button button-dark" type="submit" disabled={working || !configured}>{working ? "Preparing source-grounded analysis..." : "Analyze against saved sources"}<span aria-hidden="true">↗</span></button>
      </form>
      {result && <div className="analysis-result" aria-live="polite">
        {result.source_references.some((source) => source.source_url.includes("indiankanoon.org")) && <a className="provider-attribution" href="https://indiankanoon.org/" target="_blank" rel="noreferrer" aria-label="Powered by Indian Kanoon"><Image src="https://api.indiankanoon.org/static/pics/ikanoon6_powered_transparent.png" alt="Powered by Indian Kanoon" fill sizes="160px" /></a>}
        <div className="analysis-result-header"><span className="form-kicker">{result.provider} · {result.model}{result.used_fallback ? " · configured fallback used" : ""}</span><h3>Preliminary research assessment</h3><p>{result.summary}</p></div>
        <AnalysisPointList title="Facts stated as confirmed" items={result.confirmed_facts} sources={result.source_references} />
        <AnalysisPointList title="Allegations and assumptions" items={result.allegations_or_assumptions} sources={result.source_references} />
        <AnalysisPointList title="Missing facts" items={result.missing_facts} sources={result.source_references} />
        {result.legal_issues.length > 0 && <section className="analysis-section"><h4>Potential legal issues</h4>{result.legal_issues.map((issue, index) => <article className="analysis-point" key={index}><strong>{issue.issue}</strong><p>{issue.why_it_matters}</p><SourceLabels sourceIds={issue.source_ids} sources={result.source_references} /></article>)}</section>}
        <AnalysisPointList title="Potential claimant arguments" items={result.arguments_for_claimant} sources={result.source_references} />
        <AnalysisPointList title="Potential respondent arguments" items={result.arguments_for_respondent} sources={result.source_references} />
        <AnalysisPointList title="Unresolved questions" items={result.unresolved_questions} sources={result.source_references} />
        {result.source_references.length > 0 && <section className="analysis-section"><h4>Retrieved source passages</h4>{result.source_references.map((source) => <blockquote className="source-passage" key={source.id}><div><strong>{source.title}</strong><span>{source.reference}</span></div><p>{source.text}</p>{source.source_url && <a href={source.source_url} target="_blank" rel="noreferrer">Open source ↗</a>}</blockquote>)}</section>}
        {result.limitations.length > 0 && <section className="analysis-limitations"><h4>Limitations and uncertainty</h4><ul>{result.limitations.map((limitation, index) => <li key={index}>{limitation}</li>)}</ul></section>}
        <p className="analysis-usage">{String(result.input_tokens ?? "?") + " input tokens · " + String(result.output_tokens ?? "?") + " output tokens" + (result.estimated_cost_usd !== null ? " · estimated $" + result.estimated_cost_usd.toFixed(4) : " · cost not estimated")}</p>
      </div>}
      {usage.length > 0 && <section className="usage-history"><h3>Recent model usage</h3><div>{usage.slice(0, 12).map((run) => <article key={run.id}><span>{run.task === "embedding" ? "Semantic embedding" : "Scenario analysis"}</span><strong>{run.model}{run.used_fallback ? " · fallback" : ""}</strong><small>{formatDate(run.created_at)} · {run.input_tokens ?? "?"} in / {run.output_tokens ?? "?"} out · {run.estimated_cost_usd !== null ? "$" + run.estimated_cost_usd.toFixed(4) : "cost not estimated"}</small></article>)}</div></section>}
    </>
  );
}

function AnalysisPointList({ title, items, sources }: { title: string; items: AnalysisPoint[]; sources: CaseAnalysis["source_references"] }) {
  if (items.length === 0) return null;
  return <section className="analysis-section"><h4>{title}</h4>{items.map((item, index) => <article className="analysis-point" key={index}><p>{item.text}</p><SourceLabels sourceIds={item.source_ids} sources={sources} /></article>)}</section>;
}

function SourceLabels({ sourceIds, sources }: { sourceIds: string[]; sources: CaseAnalysis["source_references"] }) {
  const labels = sourceIds.map((id) => sources.find((source) => source.id === id)).filter((source) => source !== undefined);
  if (labels.length === 0) return null;
  return <div className="analysis-source-labels">{labels.map((source) => source.source_url ? <a key={source.id} href={source.source_url} target="_blank" rel="noreferrer">{source.title} · {source.reference}</a> : <span key={source.id}>{source.title} · {source.reference}</span>)}</div>;
}
function VerifyPanel({ detail, working, lastReview, onSubmit }: { detail: CaseDetail; working: boolean; lastReview: VerificationResult | null; onSubmit: (event: FormEvent<HTMLFormElement>) => void }) {
  return (
    <>
      <PanelHeading eyebrow="UPLOADED SOURCES ONLY" title="Verify a claim" description="Compare a claim with text extracted from this case’s uploaded documents. External judgment search does not affect this review." aside={<span className="method-chip">DOCUMENTS ONLY</span>} />
      <div className="scope-callout"><strong>Review scope</strong><p>This tool checks whether wording appears in the source passages. Related keywords do not independently establish that a legal proposition is true.</p><Link href={`/cases/${detail.id}?tab=documents`}>Review attached documents ↗</Link></div>
      {detail.documents.length === 0 && <div className="inline-empty">There are no uploaded sources yet. Add a document before submitting a claim review.</div>}
      <form className="claim-form form-stack" onSubmit={onSubmit}>
        <label htmlFor="claim-text">Legal claim or research question</label>
        <textarea id="claim-text" name="claim_text" rows={6} minLength={8} maxLength={5000} placeholder="Enter the wording you want to compare with this case’s uploaded documents…" required />
        <label htmlFor="citation">Citation string to check <span>Optional</span></label>
        <input id="citation" name="citation" maxLength={300} placeholder="e.g. (2020) 4 SCC 123" />
        <button className="button button-dark" type="submit" disabled={working || detail.documents.length === 0}>{working ? "Reviewing source text…" : "Review against documents"}<span aria-hidden="true">↗</span></button>
      </form>
      {lastReview && <div className="latest-review review-confirmation" role="status"><span className={statusClass(lastReview.verification_status)}>{lastReview.verification_status}</span><h3>Review saved.</h3><p>{lastReview.explanation}</p><Link className="text-link" href={`/cases/${detail.id}?tab=history`}>Read the sources and review history ↗</Link></div>}
    </>
  );
}

function HistoryPanel({ detail }: { detail: CaseDetail }) {
  const results = [...detail.verification_results].sort((a, b) => b.created_at.localeCompare(a.created_at));
  return (
    <>
      <PanelHeading eyebrow="REVIEW TRAIL" title="History" description="Each review records its status, scope, citation-string check, and the passages retrieved from this case’s uploaded documents." aside={<span className="count-pill">{results.length}</span>} />
      {results.length === 0 ? <div className="empty-state compact-empty"><span className="empty-state-mark" aria-hidden="true">H</span><div><h3>No reviews recorded.</h3><p>Completed claim reviews will appear here with their retrieved source passages.</p></div><Link className="button button-outline" href={`/cases/${detail.id}?tab=verify`}>Review a claim</Link></div> : <div className="result-list">
        {results.map((result) => <article className="result-card" key={result.id}>
          <div className="result-topline"><span className={statusClass(result.verification_status)}>{result.verification_status}</span><time className="result-date" dateTime={result.created_at}>{formatDate(result.created_at)}</time></div>
          <h3>{result.claim_text}</h3>
          <p className="result-explanation">{result.explanation}</p>
          <p className="scope-note"><strong>Scope:</strong> {result.scope_note}</p>
          {result.citation_check && <div className="citation-check"><span className="form-kicker">CITATION STRING CHECK</span><strong>{result.citation_check.submitted_citation}</strong><p>{result.citation_check.explanation}</p></div>}
          {result.sources.length > 0 ? <div className="source-list"><span className="form-kicker">RETRIEVED PASSAGES</span>{result.sources.map((source, index) => <blockquote className="source-passage" key={`${source.document_id}-${source.reference}-${index}`}><div><strong>{source.document_name}</strong><span>{source.reference}</span></div><p>{source.text}</p></blockquote>)}</div> : <p className="empty-source">No passage was retrieved from this case’s extracted document text.</p>}
        </article>)}
      </div>}
    </>
  );
}
