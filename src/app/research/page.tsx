"use client";

import Image from "next/image";
import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { apiRequest } from "@/lib/api";
import type { Health, PublicResearchResponse } from "@/lib/prooftrail-types";

export default function PublicResearchPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [question, setQuestion] = useState("");
  const [results, setResults] = useState<PublicResearchResponse[]>([]);
  const [conversation, setConversation] = useState<{ role: "user" | "assistant"; text: string }[]>([]);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  useEffect(() => {
    void apiRequest<Health>("/health").then(setHealth).catch((loadError: unknown) => {
      setError(loadError instanceof Error ? loadError.message : "The research service could not be reached.");
    });
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorking(true);
    setError("");
    const submittedQuestion = question.trim();
    try {
      const response = await apiRequest<PublicResearchResponse>("/public/research", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: submittedQuestion, conversation }),
      });
      setResults((current) => [...current, response].slice(-4));
      const answerText = response.findings.map((finding) => finding.text).join(" ").slice(0, 1000) || response.message;
      setConversation((current) => [...current, { role: "user" as const, text: submittedQuestion.slice(0, 1000) }, { role: "assistant" as const, text: answerText }].slice(-4));
    } catch (researchError) {
      setError(researchError instanceof Error ? researchError.message : "Public research could not be completed.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <main className="app-shell public-research-page">
      <header className="topbar public-topbar">
        <Link className="brand" href="/" aria-label="ProofTrail home"><span className="brand-mark" aria-hidden="true">P</span><span>ProofTrail</span></Link>
        <div className="topbar-meta"><Link className="docs-link" href="/">Advocate workspace</Link></div>
      </header>
      <section className="public-research-intro">
        <p className="eyebrow">PUBLIC LEGAL RESEARCH · INDIA</p>
        <h1>Start with the source.</h1>
        <p>Ask a legal research question. ProofTrail retrieves judgment passages and returns only findings linked to those passages.</p>
      </section>

      {!health?.public_research_available && (
        <aside className="provider-cost-note" role="status">
          <strong>Public research is not enabled yet.</strong>
          <span>The project administrator must configure and verify the source and model providers, confirm the source terms, and apply migration 0004. No private advocate cases are used by this page.</span>
        </aside>
      )}
      {error && <div className="alert" role="alert"><strong>Could not complete the research.</strong><span>{error}</span></div>}

      <section className="public-search-panel">
        <form className="form-stack" onSubmit={submit}>
          <label htmlFor="public-question">Question or search terms</label>
          <textarea id="public-question" rows={5} minLength={8} maxLength={3000} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Describe the legal issue or authority you want to research…" required />
          <div className="public-research-controls">
            <p>Limit: 10 searches per day across the project and 2 per network address. Provider charges may apply.</p>
            <div className="inline-actions">
              {(results.length > 0 || conversation.length > 0) && (
                <button
                  className="button button-outline"
                  type="button"
                  disabled={working}
                  onClick={() => { setResults([]); setConversation([]); setError(""); }}
                >
                  Clear session
                </button>
              )}
              <button className="button button-dark" type="submit" disabled={working || !health?.public_research_available}>{working ? "Searching sources…" : "Search and analyze"}<span aria-hidden="true">↗</span></button>
            </div>
          </div>
        </form>
      </section>
      {results.some((item) => item.reserved_cost_usd != null) && <p className="privacy-note">Estimated model-cost reservation for this session: up to ${results.reduce((sum, item) => sum + (item.reserved_cost_usd ?? 0), 0).toFixed(4)}. The server enforces a maximum of $1.00 per UTC day for public model calls; source-provider charges are separate.</p>}

      {results.map((result, resultIndex) => <section className="public-result" aria-live="polite" key={`${resultIndex}-${result.query}`}>
        <div className="section-heading"><div><span className="section-index">SOURCE-GROUNDED RESULTS</span><h2>Research response</h2></div>{result.provider && <span className="method-chip">{result.provider} · {result.model}</span>}</div>
        {result.findings.some((finding) => finding.citations.some((citation) => citation.source_url.includes("indiankanoon.org"))) && (
          <a className="provider-attribution" href="https://indiankanoon.org/" target="_blank" rel="noreferrer" aria-label="Powered by Indian Kanoon"><Image src="https://api.indiankanoon.org/static/pics/ikanoon6_powered_transparent.png" alt="Powered by Indian Kanoon" fill sizes="160px" /></a>
        )}
        <p className="public-query-label">{result.query}</p>
        {result.findings.length === 0 ? <div className="inline-empty">{result.message}</div> : result.findings.map((finding, index) => (
          <article className="public-finding" key={`${index}-${finding.text.slice(0, 32)}`}>
            <p>{finding.text}</p>
            <div className="public-citations">{finding.citations.map((citation) => <blockquote className="source-passage" key={citation.source_id}>
              <div><strong>{citation.title}</strong><span>{citation.reference}</span></div>
              <p>{citation.excerpt}</p>
              <a href={citation.source_url} target="_blank" rel="noreferrer">Open original source ↗</a>
            </blockquote>)}</div>
          </article>
        ))}
        {result.limitations.length > 0 && <div className="analysis-limitations"><h3>Coverage and limits</h3><ul>{result.limitations.map((limitation) => <li key={limitation}>{limitation}</li>)}</ul></div>}
      </section>)}

      <aside className="research-note"><span className="note-mark" aria-hidden="true">i</span><p>Public questions, the short in-browser conversation, and retrieved public judgment passages may be sent to the configured legal-source and model providers. The conversation is held only in this browser session; this page does not read private case files. Responses are research aids, not legal advice; verify the original source and current status.</p></aside>
      <footer className="footer"><span>ProofTrail</span><span>Public research · No case workspace access</span><Link href="/">Advocate workspace</Link></footer>
    </main>
  );
}
