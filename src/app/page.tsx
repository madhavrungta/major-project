"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { apiRequest } from "@/lib/api";
import type { CaseSummary } from "@/lib/prooftrail-types";
import { formatDate } from "@/lib/prooftrail-types";
import { useWorkspaceAccess, WorkspaceFooter, WorkspaceHeader, WorkspaceNotice } from "@/components/workspace-shell";

export default function HomePage() {
  const router = useRouter();
  const access = useWorkspaceAccess();
  const { ready: accessReady, error: accessError, markConnected } = access;
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (dialogOpen && dialogRef.current && !dialogRef.current.open) dialogRef.current.showModal();
    if (!dialogOpen && dialogRef.current?.open) dialogRef.current.close();
  }, [dialogOpen]);

  useEffect(() => {
    if (!accessReady) return;
    let current = true;
    async function loadCases() {
      if (accessError) {
        setError(accessError);
        setLoading(false);
        return;
      }
      try {
        const rows = await apiRequest<CaseSummary[]>("/cases");
        if (current) {
          setCases(rows);
          markConnected();
        }
      } catch (loadError) {
        if (current) setError(loadError instanceof Error ? loadError.message : "Cases could not be loaded.");
      } finally {
        if (current) setLoading(false);
      }
    }
    void loadCases();
    return () => { current = false; };
  }, [accessReady, accessError, markConnected]);

  async function createCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setWorking(true);
    const values = new FormData(event.currentTarget);
    try {
      const created = await apiRequest<CaseSummary>("/cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: values.get("title"), facts: values.get("facts"), court: values.get("court") || null,
          case_number: values.get("case_number") || null, jurisdiction: values.get("jurisdiction") || null,
          filing_date: values.get("filing_date") || null,
        }),
      });
      setDialogOpen(false);
      router.push(`/cases/${created.id}?tab=overview`);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : "The case could not be created.");
    } finally {
      setWorking(false);
    }
  }

  const mode = access.health?.storage_mode ?? "local-development";

  return (
    <main className="app-shell">
      <WorkspaceHeader access={access} />
      <WorkspaceNotice mode={mode} />

      <section className="dashboard-intro">
        <div>
          <p className="eyebrow">LEGAL RESEARCH WORKSPACE <span>·</span> INDIA</p>
          <h1>Research, with a clear trail.</h1>
          <p className="intro-copy">Keep case materials together, find relevant judgments, and compare claims with the sources you upload.</p>
        </div>
        <button className="button button-dark create-primary" type="button" onClick={() => { setError(""); setDialogOpen(true); }}>
          <span aria-hidden="true">＋</span> Create case
        </button>
      </section>

      {error && <div className="alert" role="alert"><strong>Could not complete that action.</strong><span>{error}</span></div>}

      <section className="case-index" aria-labelledby="case-index-title">
        <div className="case-index-heading">
          <div><p className="eyebrow">YOUR WORKSPACE</p><h2 id="case-index-title">Cases</h2></div>
          <span className="count-pill" aria-label={`${cases.length} cases`}>{cases.length}</span>
        </div>
        {loading ? (
          <div className="loading-panel"><span className="spinner" /> Loading your cases…</div>
        ) : error ? (
          <div className="empty-state"><span className="empty-state-mark" aria-hidden="true">!</span><div><h3>Cases could not be loaded.</h3><p>Check that the API is running and your connection settings are correct.</p></div><button className="button button-outline" type="button" onClick={() => window.location.reload()}>Try again</button></div>
        ) : cases.length === 0 ? (
          <div className="empty-state">
            <span className="empty-state-mark" aria-hidden="true">P</span>
            <div><h3>Your workspace starts here.</h3><p>Create a case to gather documents and review a legal claim against its sources.</p></div>
          </div>
        ) : (
          <div className="case-list">
            {cases.map((item) => (
              <Link className="case-item" key={item.id} href={`/cases/${item.id}?tab=overview`}>
                <span className="case-card-top"><span className="case-item-title">{item.title}</span><span className="case-arrow" aria-hidden="true">↗</span></span>
                <span className="case-item-facts">{item.facts.trim() || "No case notes yet."}</span>
                <span className="case-item-meta"><span>{item.documents_count} {item.documents_count === 1 ? "document" : "documents"}</span><span>{item.results_count} {item.results_count === 1 ? "review" : "reviews"}</span><span>Updated {formatDate(item.updated_at)}</span></span>
              </Link>
            ))}
          </div>
        )}
      </section>

      <aside className="research-note"><span className="note-mark" aria-hidden="true">i</span><p>ProofTrail supports human research and review. It does not provide legal advice or determine admissibility.</p></aside>
      <WorkspaceFooter mode={mode} />

      <dialog ref={dialogRef} className="modal" aria-labelledby="create-case-title" onClose={() => setDialogOpen(false)} onCancel={() => setDialogOpen(false)}>
        <div className="modal-heading"><div><p className="eyebrow">NEW WORKSPACE</p><h2 id="create-case-title">Create a case</h2></div><button className="icon-button" type="button" aria-label="Close dialog" onClick={() => setDialogOpen(false)}>×</button></div>
        <p className="modal-copy">Start with a name. You can add source documents and notes at any time.</p>
        <form className="form-stack" onSubmit={createCase}>
          <label htmlFor="case-title">Case name</label>
          <input id="case-title" name="title" minLength={2} maxLength={160} placeholder="e.g. Contract review" required autoFocus />
          <label htmlFor="case-facts">Facts or research question <span>Optional</span></label>
          <textarea id="case-facts" name="facts" rows={4} maxLength={10000} placeholder="Record the facts provided or the question to research." />
          <div className="case-metadata-grid create-case-metadata">
            <label>Court<input name="court" maxLength={200} placeholder="e.g. High Court of Delhi" /></label>
            <label>Case number<input name="case_number" maxLength={120} placeholder="Optional" /></label>
            <label>Jurisdiction<input name="jurisdiction" maxLength={200} placeholder="Optional" /></label>
            <label>Filing date<input name="filing_date" type="date" /></label>
          </div>
          {error && <p className="auth-error" role="alert">{error}</p>}
          <div className="modal-actions"><button className="button button-outline" type="button" onClick={() => setDialogOpen(false)}>Cancel</button><button className="button button-dark" type="submit" disabled={working}>{working ? "Creating…" : "Create case"}<span aria-hidden="true">↗</span></button></div>
        </form>
      </dialog>
    </main>
  );
}
