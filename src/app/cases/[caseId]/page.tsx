"use client";

import Image from "next/image";
import Link from "next/link";
import { FormEvent, ReactNode, Suspense, useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";

import { useWorkspaceAccess, WorkspaceFooter, WorkspaceHeader, WorkspaceNotice } from "@/components/workspace-shell";
import { apiDownload, apiRequest } from "@/lib/api";
import { AnalysisPoint, CASE_TABS, CaseAnalysis, CaseDetail, CaseTab, DocumentSummary, EvidenceContextReview, EvidenceSummary, formatBytes, formatDate, isCaseTab, LegalSearchResponse, ModelRunSummary, ResearchDocumentSummary, statusClass, TimelineEvent, VerificationResult } from "@/lib/prooftrail-types";

type TimelineRevision = { id: string; changed_at: string; before_snapshot: Record<string, unknown>; after_snapshot: Record<string, unknown> };
type EvidenceCustodyEntry = { id: string; action: string; detail: Record<string, unknown>; occurred_at: string };
type EvidenceAnalysisEntry = { id: string; created_at: string; metadata: Record<string, unknown>; findings: unknown };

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
        body: JSON.stringify({
          title: values.get("title"), facts: values.get("facts"), court: values.get("court") || null,
          case_number: values.get("case_number") || null, parties: splitList(values.get("parties")),
          jurisdiction: values.get("jurisdiction") || null, filing_date: values.get("filing_date") || null,
          case_stage: values.get("case_stage") || null, external_references: splitList(values.get("external_references")),
        }),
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
            <div className="case-header-main"><p className="eyebrow">CASE WORKSPACE <span>·</span> OPENED {formatDate(caseDetail.created_at).toUpperCase()}</p><h1>{caseDetail.title}</h1><p className="case-header-subtitle">{caseDetail.facts.trim() || "A private workspace for source documents and legal research."}</p><p className="case-header-subtitle case-metadata-line">{[caseDetail.court, caseDetail.case_number, caseDetail.jurisdiction, caseDetail.case_stage].filter(Boolean).join(" · ")}</p></div>
            <div className="case-actions"><span className="case-code">CASE / {caseDetail.id.slice(0, 8).toUpperCase()}</span><button className="text-button" type="button" onClick={() => setEditing((value) => !value)}>{editing ? "Cancel edit" : "Edit case"}</button><button className="text-button danger-link" type="button" onClick={() => void deleteCase()} disabled={working}>Delete</button></div>
          </header>
          {editing && (
            <form className="edit-case-form form-stack" onSubmit={saveCase}>
              <label htmlFor="edit-case-title">Case name</label><input id="edit-case-title" name="title" minLength={2} maxLength={160} defaultValue={caseDetail.title} required />
              <label htmlFor="edit-case-facts">Facts or research question</label><textarea id="edit-case-facts" name="facts" rows={4} maxLength={10000} defaultValue={caseDetail.facts} />
              <div className="case-metadata-grid">
                <label>Court<input name="court" maxLength={200} defaultValue={caseDetail.court ?? ""} /></label>
                <label>Case number<input name="case_number" maxLength={120} defaultValue={caseDetail.case_number ?? ""} /></label>
                <label>Jurisdiction<input name="jurisdiction" maxLength={200} defaultValue={caseDetail.jurisdiction ?? ""} /></label>
                <label>Filing date<input name="filing_date" type="date" defaultValue={caseDetail.filing_date ?? ""} /></label>
                <label>Current stage<input name="case_stage" maxLength={200} defaultValue={caseDetail.case_stage ?? ""} /></label>
                <label>Parties <small>Separate names with commas or new lines.</small><textarea name="parties" rows={2} defaultValue={caseDetail.parties.join(", ")} /></label>
                <label className="metadata-wide">External case references <small>URLs, one per line.</small><textarea name="external_references" rows={2} defaultValue={caseDetail.external_references.join("\n")} /></label>
              </div>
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
            {selectedTab === "timeline" && <TimelinePanel caseId={caseId} />}
            {selectedTab === "documents" && <DocumentsPanel detail={caseDetail} mode={mode} working={working} documentText={documentText} loadingDocumentId={loadingDocumentId} onUpload={uploadDocument} onToggleDocument={toggleDocument} />}
            {selectedTab === "evidence" && <EvidencePanel caseId={caseId} mode={mode} ocrConfigured={access.health?.ocr_configured ?? false} />}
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

function TimelinePanel({ caseId }: { caseId: string }) {
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [editingId, setEditingId] = useState("");
  const [revisions, setRevisions] = useState<Record<string, TimelineRevision[]>>({});

  async function reload() {
    setEvents(await apiRequest<TimelineEvent[]>(`/cases/${caseId}/timeline`));
  }
  useEffect(() => {
    let active = true;
    void apiRequest<TimelineEvent[]>(`/cases/${caseId}/timeline`).then((items) => { if (active) setEvents(items); }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : "Timeline events could not be loaded.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [caseId]);

  async function addEvent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setWorking(true);
    setError("");
    try {
      const reminder = String(values.get("reminder_at") ?? "");
      await apiRequest<TimelineEvent>(`/cases/${caseId}/timeline`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_date: values.get("event_date"), title: values.get("title"), description: values.get("description"),
          source_type: "manual", source_label: values.get("source_label") || "Advocate entry",
          source_url: values.get("source_url") || null, reminder_at: reminder ? new Date(reminder).toISOString() : null,
        }),
      });
      form.reset();
      await reload();
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : "Timeline event could not be saved.");
    } finally { setWorking(false); }
  }

  async function correctEvent(event: FormEvent<HTMLFormElement>, item: TimelineEvent) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setWorking(true);
    setError("");
    try {
      const reminder = String(values.get("reminder_at") ?? "");
      await apiRequest<TimelineEvent>(`/cases/${caseId}/timeline/${item.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_date: values.get("event_date"), title: values.get("title"), description: values.get("description"),
          source_label: values.get("source_label") || null, source_url: values.get("source_url") || null,
          reminder_at: reminder ? new Date(reminder).toISOString() : null,
        }),
      });
      setEditingId("");
      await reload();
      if (revisions[item.id]) {
        const updatedRevisions = await apiRequest<TimelineRevision[]>(`/cases/${caseId}/timeline/${item.id}/revisions`);
        setRevisions((current) => ({ ...current, [item.id]: updatedRevisions }));
      }
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Timeline correction could not be saved.");
    } finally { setWorking(false); }
  }

  async function completeReminder(item: TimelineEvent) {
    try {
      await apiRequest(`/cases/${caseId}/timeline/${item.id}`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reminder_completed_at: new Date().toISOString() }),
      });
      await reload();
    } catch (updateError) { setError(updateError instanceof Error ? updateError.message : "Reminder status could not be updated."); }
  }

  async function showRevisions(item: TimelineEvent) {
    if (revisions[item.id]) { setRevisions((current) => { const next = { ...current }; delete next[item.id]; return next; }); return; }
    try {
      const rows = await apiRequest<TimelineRevision[]>(`/cases/${caseId}/timeline/${item.id}/revisions`);
      setRevisions((current) => ({ ...current, [item.id]: rows }));
    } catch (revisionError) { setError(revisionError instanceof Error ? revisionError.message : "Timeline correction history could not be loaded."); }
  }

  return <>
    <PanelHeading eyebrow="COURT ACTIVITY" title="Case timeline" description="Record hearings and case milestones. Events entered manually are labeled as advocate-supplied; external events require a source link." aside={<span className="method-chip">MANUAL SOURCES</span>} />
    <form className="form-stack timeline-form" onSubmit={addEvent}>
      <h3>Add a timeline event</h3>
      <div className="case-metadata-grid">
        <label>Event date<input name="event_date" type="date" required /></label>
        <label>Title<input name="title" maxLength={200} required placeholder="e.g. Next hearing" /></label>
        <label>Source label<input name="source_label" maxLength={300} placeholder="Court order, advocate note…" /></label>
        <label>Source URL<input name="source_url" type="url" maxLength={2000} placeholder="Optional link to the source" /></label>
        <label>Reminder<input name="reminder_at" type="datetime-local" /></label>
        <label className="metadata-wide">Description<textarea name="description" rows={3} maxLength={10000} placeholder="Add the event detail or note." /></label>
      </div>
      <div className="inline-actions"><button className="button button-dark" type="submit" disabled={working}>{working ? "Saving…" : "Add event"}</button></div>
    </form>
    {error && <p className="auth-error" role="alert">{error}</p>}
    {loading ? <p className="empty-inline">Loading timeline…</p> : events.length === 0 ? <div className="inline-empty">No court events yet. Add a hearing date or case milestone above.</div> : <div className="timeline-list">
      {events.map((item) => <article className="timeline-item" key={item.id}>
        {editingId === item.id ? <form className="form-stack" onSubmit={(event) => void correctEvent(event, item)}>
          <div className="case-metadata-grid">
            <label>Event date<input name="event_date" type="date" defaultValue={item.event_date.slice(0, 10)} required /></label>
            <label>Title<input name="title" maxLength={200} defaultValue={item.title} required /></label>
            <label>Source label<input name="source_label" maxLength={300} defaultValue={item.source_label ?? ""} /></label>
            <label>Source URL<input name="source_url" type="url" maxLength={2000} defaultValue={item.source_url ?? ""} /></label>
            <label>Reminder<input name="reminder_at" type="datetime-local" defaultValue={toLocalDateTimeInput(item.reminder_at)} /></label>
            <label className="metadata-wide">Description<textarea name="description" rows={3} maxLength={10000} defaultValue={item.description} /></label>
          </div>
          <div className="inline-actions"><button className="button button-outline" type="button" onClick={() => setEditingId("")}>Cancel</button><button className="button button-dark" disabled={working}>Save correction</button></div>
        </form> : <>
          <div className="timeline-item-date"><strong>{formatDate(item.event_date)}</strong><span>{item.source_type === "manual" ? "Advocate supplied" : item.source_type}</span></div>
          <div className="timeline-item-content"><h3>{item.title}</h3>{item.description && <p>{item.description}</p>}
            {(item.source_label || item.source_url) && <p className="timeline-source">{item.source_label || "Source"}{item.source_url && <> · <a href={item.source_url} target="_blank" rel="noreferrer">Open link ↗</a></>}</p>}
            {item.reminder_at && <p className={`timeline-reminder ${item.reminder_completed_at ? "is-complete" : ""}`}>Reminder {item.reminder_completed_at ? "completed" : "due"}: {new Date(item.reminder_at).toLocaleString("en-IN")}{!item.reminder_completed_at && <button className="text-button" type="button" onClick={() => void completeReminder(item)}>Mark done</button>}</p>}
            <div className="inline-actions timeline-actions"><button className="text-button" type="button" onClick={() => setEditingId(item.id)}>Correct event</button><button className="text-button" type="button" onClick={() => void showRevisions(item)}>Correction history</button></div>
            {revisions[item.id]?.map((revision) => <details className="timeline-revision" key={revision.id}><summary>Changed {new Date(revision.changed_at).toLocaleString("en-IN")}</summary><pre>{JSON.stringify({ before: revision.before_snapshot, after: revision.after_snapshot }, null, 2)}</pre></details>)}
          </div>
        </>}
      </article>)}
    </div>}
    <p className="privacy-note">Reminder dates are stored in the case timeline; ProofTrail does not send push notifications or retrieve a court docket feed. Check official court sources for current events.</p>
  </>;
}

function EvidencePanel({ caseId, mode, ocrConfigured }: { caseId: string; mode: "local-development" | "supabase"; ocrConfigured: boolean }) {
  const [items, setItems] = useState<EvidenceSummary[]>([]);
  const [workingId, setWorkingId] = useState("");
  const [error, setError] = useState("");
  const [review, setReview] = useState<EvidenceContextReview | null>(null);
  const [selectedText, setSelectedText] = useState("");
  const [custody, setCustody] = useState<Record<string, EvidenceCustodyEntry[]>>({});
  const [analysisHistory, setAnalysisHistory] = useState<Record<string, EvidenceAnalysisEntry[]>>({});

  async function reload() { setItems(await apiRequest<EvidenceSummary[]>(`/cases/${caseId}/evidence`)); }
  useEffect(() => {
    let active = true;
    void apiRequest<EvidenceSummary[]>(`/cases/${caseId}/evidence`).then((rows) => { if (active) setItems(rows); }).catch((loadError: unknown) => {
      if (active) setError(loadError instanceof Error ? loadError.message : "Evidence could not be loaded.");
    });
    return () => { active = false; };
  }, [caseId]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setWorkingId("upload");
    setError("");
    try {
      await apiRequest<EvidenceSummary>(`/cases/${caseId}/evidence`, { method: "POST", body: new FormData(form) });
      form.reset();
      await reload();
    } catch (uploadError) { setError(uploadError instanceof Error ? uploadError.message : "Evidence upload failed."); }
    finally { setWorkingId(""); }
  }

  async function extract(item: EvidenceSummary) {
    const kind = String(item.metadata.media_kind ?? "");
    const external = kind === "audio" || kind === "video";
    if (external && !window.confirm("This audio/video file will be sent to the transcription provider configured by the project owner. It may contain sensitive case information and may incur provider charges. Continue?")) return;
    setWorkingId(item.id);
    setError("");
    try {
      const updated = await apiRequest<EvidenceSummary>(`/cases/${caseId}/evidence/${item.id}/extract`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ consent_to_external_processing: external }),
      });
      setItems((current) => current.map((row) => row.id === updated.id ? updated : row));
      if (custody[item.id]) {
        const rows = await apiRequest<EvidenceCustodyEntry[]>(`/cases/${caseId}/evidence/${item.id}/custody`);
        setCustody((current) => ({ ...current, [item.id]: rows }));
      }
    } catch (extractError) { setError(extractError instanceof Error ? extractError.message : "Evidence text extraction failed."); }
    finally { setWorkingId(""); }
  }

  async function openText(item: EvidenceSummary) {
    setWorkingId(item.id);
    try {
      const full = await apiRequest<EvidenceSummary>(`/cases/${caseId}/evidence/${item.id}`);
      setSelectedText((current) => current && current.startsWith(`${item.id}\n`) ? "" : `${item.id}\n${full.extracted_text ?? "No extracted text is saved."}`);
      setItems((current) => current.map((row) => row.id === item.id ? full : row));
    } catch (openError) { setError(openError instanceof Error ? openError.message : "Evidence text could not be opened."); }
    finally { setWorkingId(""); }
  }

  async function downloadOriginal(item: EvidenceSummary) {
    setWorkingId(item.id);
    try {
      const blob = await apiDownload(`/cases/${caseId}/evidence/${item.id}/download`);
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = item.original_filename;
      anchor.click();
      URL.revokeObjectURL(objectUrl);
      const rows = await apiRequest<EvidenceCustodyEntry[]>(`/cases/${caseId}/evidence/${item.id}/custody`);
      setCustody((current) => ({ ...current, [item.id]: rows }));
    } catch (downloadError) { setError(downloadError instanceof Error ? downloadError.message : "Original evidence could not be downloaded."); }
    finally { setWorkingId(""); }
  }

  async function contextualReview(item: EvidenceSummary) {
    if (!window.confirm("This sends this case description and the evidence's extracted text to the configured LLM provider for contextual comparison. Continue?")) return;
    setWorkingId(item.id);
    setError("");
    setReview(null);
    try {
      const result = await apiRequest<EvidenceContextReview>(`/cases/${caseId}/evidence/${item.id}/contextual-review`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ consent_to_external_processing: true }),
      });
      setReview(result);
      if (custody[item.id]) {
        const rows = await apiRequest<EvidenceCustodyEntry[]>(`/cases/${caseId}/evidence/${item.id}/custody`);
        setCustody((current) => ({ ...current, [item.id]: rows }));
      }
      if (analysisHistory[item.id]) {
        const historyRows = await apiRequest<EvidenceAnalysisEntry[]>(`/cases/${caseId}/evidence/${item.id}/analyses`);
        setAnalysisHistory((current) => ({ ...current, [item.id]: historyRows }));
      }
    } catch (reviewError) { setError(reviewError instanceof Error ? reviewError.message : "Contextual evidence review failed."); }
    finally { setWorkingId(""); }
  }

  async function loadCustody(item: EvidenceSummary) {
    if (custody[item.id]) { setCustody((current) => { const next = { ...current }; delete next[item.id]; return next; }); return; }
    try {
      const rows = await apiRequest<EvidenceCustodyEntry[]>(`/cases/${caseId}/evidence/${item.id}/custody`);
      setCustody((current) => ({ ...current, [item.id]: rows }));
    } catch (custodyError) { setError(custodyError instanceof Error ? custodyError.message : "Evidence custody history could not be loaded."); }
  }

  async function loadAnalysisHistory(item: EvidenceSummary) {
    if (analysisHistory[item.id]) { setAnalysisHistory((current) => { const next = { ...current }; delete next[item.id]; return next; }); return; }
    try {
      const rows = await apiRequest<EvidenceAnalysisEntry[]>(`/cases/${caseId}/evidence/${item.id}/analyses`);
      setAnalysisHistory((current) => ({ ...current, [item.id]: rows }));
    } catch (historyError) { setError(historyError instanceof Error ? historyError.message : "Evidence analysis history could not be loaded."); }
  }

  return <>
    <PanelHeading eyebrow="EVIDENCE INTAKE" title="Media and forensic triage" description="Preserve the original upload, record its SHA-256 hash and custody events, then extract readable text where a local or configured provider supports it." aside={<span className="method-chip">{ocrConfigured ? "LOCAL OCR READY" : "OCR UNAVAILABLE"}</span>} />
    <div className="provider-cost-note"><strong>Authenticity status: not assessed</strong><span>ProofTrail has no validated AI-generation detector or cryptographic C2PA verifier configured. Metadata and OCR/transcripts are signals with limits; they cannot prove that media is real or AI-generated.</span></div>
    <p className="privacy-note">{mode === "supabase" ? "Original evidence is stored in the private Supabase bucket." : "Original evidence is stored under .data/uploads on this machine."} Files are SHA-256 hashed at intake and added to the custody log. Images use local Tesseract OCR when installed. Audio/video is sent to the configured transcription provider only after confirmation.</p>
    <form className="upload-form" onSubmit={upload}>
      <label className="file-picker"><span className="upload-symbol" aria-hidden="true">↑</span><span><strong>Choose evidence</strong><small>JPG, PNG, WEBP, HEIC, WAV, MP3, M4A, MP4, or MOV · up to 15 MB</small></span><input name="file" type="file" accept=".jpg,.jpeg,.png,.webp,.heic,.wav,.mp3,.m4a,.mp4,.mov" required /></label>
      <button className="button button-dark" type="submit" disabled={workingId === "upload"}>{workingId === "upload" ? "Uploading…" : "Upload evidence"}</button>
    </form>
    {error && <div className="alert" role="alert">{error}</div>}
    {items.length === 0 ? <div className="inline-empty">No evidence has been added to this case.</div> : <div className="evidence-list">{items.map((item) => {
      const metadata = item.metadata as { media_kind?: string; content_credentials_marker_detected?: boolean; image?: { width?: number; height?: number; exif?: Record<string, string> }; ai_generation_assessment?: { status?: string } };
      const chosenText = selectedText.startsWith(`${item.id}\n`) ? selectedText.slice(item.id.length + 1) : "";
      return <article className="evidence-row" key={item.id}>
        <div className="document-info"><strong>{item.original_filename}</strong><span>{metadata.media_kind ?? item.media_type} · {formatBytes(item.file_size)} · SHA-256 {item.sha256}</span>
          {metadata.image?.width && <span>{metadata.image.width} × {metadata.image.height} px</span>}
          <span>AI-generation assessment: not assessed · C2PA verification: not available{metadata.content_credentials_marker_detected ? " · marker detected, signature not verified" : ""}</span>
          {item.metadata.extraction_method !== undefined && <span>Text extraction method: {String(item.metadata.extraction_method)}</span>}
        </div>
        <div className="inline-actions evidence-actions">
          <button className="text-button" type="button" disabled={workingId === item.id} onClick={() => void downloadOriginal(item)}>Download original</button>
          <button className="text-button" type="button" disabled={workingId === item.id} onClick={() => void extract(item)}>{workingId === item.id ? "Processing…" : item.extraction_status === "extracted" ? "Extract again" : metadata.media_kind === "image" ? "Run local OCR" : "Transcribe with consent"}</button>
          {item.extraction_status === "extracted" && <button className="text-button" type="button" onClick={() => void openText(item)}>View extracted text</button>}
          {item.extraction_status === "extracted" && <button className="text-button" type="button" disabled={workingId === item.id} onClick={() => void contextualReview(item)}>Compare with case description</button>}
          <button className="text-button" type="button" onClick={() => void loadCustody(item)}>Custody log</button>
          <button className="text-button" type="button" onClick={() => void loadAnalysisHistory(item)}>Review history</button>
        </div>
        {chosenText && <pre className="document-preview">{chosenText}</pre>}
        {custody[item.id]?.map((entry) => <p className="custody-entry" key={entry.id}>{entry.action} · {new Date(entry.occurred_at).toLocaleString("en-IN")} {entry.detail.sha256 ? `· ${String(entry.detail.sha256)}` : ""}</p>)}
        {analysisHistory[item.id]?.map((entry) => <details className="timeline-revision evidence-review-history" key={entry.id}><summary>Review saved {new Date(entry.created_at).toLocaleString("en-IN")} · {String(entry.metadata.model ?? "model")}</summary><pre>{JSON.stringify(entry.findings, null, 2)}</pre></details>)}
      </article>;
    })}</div>}
    {review && <section className="analysis-result" aria-live="polite">
      <div className="analysis-result-header"><span className="form-kicker">{review.provider} · {review.model}</span><h3>Preliminary evidence/context comparison</h3><p>{review.summary}</p><SourceLabels sourceIds={review.summary_source_ids} sources={review.source_passages} /></div>
      {[...[{ title: "Details that appear consistent", items: review.matched_details }, { title: "Conflicting or unclear details", items: review.conflicting_or_unclear_details }]].map((section) => section.items.length > 0 && <section className="analysis-section" key={section.title}><h4>{section.title}</h4>{section.items.map((entry, index) => <article className="analysis-point" key={index}><p>{entry.text}</p><SourceLabels sourceIds={entry.source_ids} sources={review.source_passages} /></article>)}</section>)}
      {review.missing_context.length > 0 && <section className="analysis-section"><h4>Context to check</h4><ul>{review.missing_context.map((line, index) => <li key={index}>{line}</li>)}</ul></section>}
      {review.next_steps.length > 0 && <section className="analysis-section"><h4>Possible investigative questions</h4><ul>{review.next_steps.map((line, index) => <li key={index}>{line}</li>)}</ul></section>}
      {review.limitations.length > 0 && <section className="analysis-limitations"><h4>Limitations</h4><ul>{review.limitations.map((line, index) => <li key={index}>{line}</li>)}</ul></section>}
    </section>}
  </>;
}

function splitList(value: FormDataEntryValue | null): string[] {
  return String(value ?? "").split(/[\n,]+/).map((item) => item.trim()).filter(Boolean).slice(0, 20);
}

function toLocalDateTimeInput(value: string | null): string {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}T${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`;
}

function OverviewPanel({ detail, caseId }: { detail: CaseDetail; caseId: string }) {
  const latest = [...detail.verification_results].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  async function exportAudit() {
    setExporting(true);
    setExportError("");
    try {
      const blob = await apiDownload(`/cases/${caseId}/audit-export`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `prooftrail-case-${caseId.slice(0, 8)}-audit.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (error) { setExportError(error instanceof Error ? error.message : "The audit manifest could not be downloaded."); }
    finally { setExporting(false); }
  }
  return (
    <>
      <PanelHeading eyebrow="CASE OVERVIEW" title="A clear view of the work." description="Case notes, source material, and review activity are kept together here." aside={<button className="button button-outline" type="button" onClick={() => void exportAudit()} disabled={exporting}>{exporting ? "Preparing export…" : "Download audit"}</button>} />
      {exportError && <p className="auth-error" role="alert">{exportError}</p>}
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
