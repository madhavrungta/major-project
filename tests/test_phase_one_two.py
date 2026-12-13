import asyncio
import json

import httpx
from fastapi.testclient import TestClient

from backend.app import config, legal_sources, llm
from backend.app.auth import Principal, current_principal
from backend.app.documents import Passage
from backend.app.llm import ChatResult
from backend.app.legal_sources import LegalResearchDocument
from backend.app.main import app
from backend.app import research_repository, supabase_gateway
from backend.app.retrieval import retrieve_hybrid
from backend.app.retrieval_eval import BenchmarkQuery, evaluate_retrieval


def test_indian_kanoon_document_is_chunked_with_source_labels_and_metadata(monkeypatch):
    monkeypatch.setattr(config, "INDIANKANOON_API_TOKEN", "test-server-token")

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/doc/12345/"
        assert request.headers["authorization"] == "Token test-server-token"
        return httpx.Response(
            200,
            json={
                "title": "<b>Example decision</b>",
                "docsource": "Supreme Court of India",
                "date": "12-03-2024",
                "citation": "2024 SCC 18",
                "doc": '<p id="p_12">First sourced paragraph.</p><p>Second paragraph with <b>markup</b>.</p><script>secret()</script>',
            },
        )

    monkeypatch.setattr(legal_sources, "_transport", httpx.MockTransport(respond))
    result = asyncio.run(legal_sources.fetch_indian_judgment("12345", Principal("user", "token")))

    assert result.title == "Example decision"
    assert result.court is None
    assert result.metadata["docsource"] == "Supreme Court of India"
    assert result.judgment_date == "2024-03-12"
    assert result.paragraphs[0]["reference"] == "Paragraph 12"
    assert result.paragraphs[1]["reference"] == "Text block 2"
    assert "secret()" not in result.full_text
    assert result.metadata["citation"] == "2024 SCC 18"


def test_hybrid_retrieval_and_evaluation_metrics_use_sources_and_citations():
    passages = [
        Passage(
            reference="Paragraph 8",
            text="This synthetic source discusses a duty of care and negligence.",
            source_id="source-1",
            embedding=[1.0, 0.0],
            metadata={"citation": "2021 SCC 44", "source_url": "https://example.test/1", "title": "Synthetic record"},
        ),
        Passage(
            reference="Text block 2",
            text="This unrelated synthetic source discusses a rental agreement.",
            source_id="source-2",
            embedding=[0.0, 1.0],
            metadata={"citation": "", "source_url": "https://example.test/2", "title": "Other record"},
        ),
    ]
    query = "negligence 2021 SCC 44"
    ranked = retrieve_hybrid(query, passages, query_embedding=[1.0, 0.0])
    metrics = evaluate_retrieval(
        [BenchmarkQuery("synthetic-1", query, frozenset({"source-1"}), "2021 SCC 44")],
        passages,
        lambda text, items, limit: retrieve_hybrid(text, items, limit, query_embedding=[1.0, 0.0]),
        k=1,
    )

    assert ranked[0][0].source_id == "source-1"
    assert metrics.recall_at_k == 1
    assert metrics.precision_at_k == 1
    assert metrics.mean_reciprocal_rank == 1
    assert metrics.ndcg_at_k == 1
    assert metrics.citation_retrieval_accuracy == 1
    assert metrics.source_completeness == 1


def test_llm_openai_compatible_chat_is_structured_and_tracks_usage(monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://model.test/v1")
    monkeypatch.setattr(config, "LLM_API_KEY", "server-only-test-key")
    monkeypatch.setattr(config, "LLM_MODEL", "mock-legal-model")
    monkeypatch.setattr(config, "LLM_PROVIDER", "test-provider")
    monkeypatch.setattr(config, "LLM_INPUT_COST_PER_1K_USD", "0.10")
    monkeypatch.setattr(config, "LLM_OUTPUT_COST_PER_1K_USD", "0.20")

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["response_format"] == {"type": "json_object"}
        assert body["model"] == "mock-legal-model"
        assert request.headers["authorization"] == "Bearer server-only-test-key"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"summary":"Grounded response"}'}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500},
            },
        )

    monkeypatch.setattr(llm, "_transport", httpx.MockTransport(respond))
    result = asyncio.run(llm.chat_json("Only use supplied sources.", "Analyze this scenario."))

    assert result.content == {"summary": "Grounded response"}
    assert result.provider == "test-provider"
    assert result.input_tokens == 1000
    assert result.output_tokens == 500
    assert result.estimated_cost_usd == 0.2


def test_analysis_requires_llm_setup_without_contacting_supabase(monkeypatch):
    monkeypatch.setattr(config, "STORAGE_MODE", "supabase")
    monkeypatch.setattr(config, "llm_configured", lambda: False)
    app.dependency_overrides[current_principal] = lambda: Principal("user", "token")
    try:
        response = TestClient(app).post(
            "/api/cases/00000000-0000-0000-0000-000000000001/analyze",
            json={"scenario": "A sufficiently long scenario for legal research."},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert "Configure an LLM provider" in response.json()["detail"]


def test_analysis_rejects_model_citations_outside_retrieved_context(monkeypatch):
    from backend.app import main, research_repository, supabase_repository

    case_id = "00000000-0000-0000-0000-000000000001"
    source_id = "passage-1"
    content = {
        "summary": "A cautious analysis.",
        "confirmed_facts": [],
        "allegations_or_assumptions": [],
        "missing_facts": [],
        "legal_issues": [],
        "arguments_for_claimant": [],
        "arguments_for_respondent": [],
        "unresolved_questions": [],
        "citations": [{"source_id": "not-retrieved", "supports": "Unsupported citation."}],
        "limitations": [],
    }

    async def fake_case(_case_id: str, _principal: Principal):
        return {"id": case_id, "title": "Synthetic matter", "facts": "Synthetic facts only."}

    async def fake_passages(_principal: Principal, _limit: int = 2500):
        return [Passage(reference="Text block 1", text="Synthetic passage.", source_id=source_id, metadata={"source_url": "https://example.test"})]

    async def fake_run(*_args, **_kwargs):
        return None

    async def fake_chat(*_args, **_kwargs):
        return ChatResult(content=content, provider="test", model="mock", used_fallback=False, input_tokens=10, output_tokens=10, estimated_cost_usd=None)

    monkeypatch.setattr(config, "STORAGE_MODE", "supabase")
    monkeypatch.setattr(config, "llm_configured", lambda: True)
    monkeypatch.setattr(supabase_repository, "get_case", fake_case)
    monkeypatch.setattr(research_repository, "search_passages", fake_passages)
    monkeypatch.setattr(research_repository, "record_model_run", fake_run)
    monkeypatch.setattr(main.llm, "chat_json", fake_chat)
    app.dependency_overrides[current_principal] = lambda: Principal("user", "token")
    try:
        response = TestClient(app).post(
            f"/api/cases/{case_id}/analyze",
            json={"scenario": "A sufficiently detailed synthetic scenario for analysis."},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 502
    assert "source that was not supplied" in response.json()["detail"]


def test_research_document_is_saved_through_user_scoped_supabase_rpc(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://supabase.test")
    monkeypatch.setattr(config, "SUPABASE_PUBLISHABLE_KEY", "publishable-test-key")
    document_id = "00000000-0000-0000-0000-000000000002"
    seen_rpc = False

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal seen_rpc
        assert request.headers["apikey"] == "publishable-test-key"
        assert request.headers["authorization"] == "Bearer user-session-token"
        if request.url.path == "/rest/v1/rpc/store_legal_research_document":
            body = json.loads(request.content)
            assert body["p_provider"] == "Indian Kanoon"
            assert body["p_metadata"]["citation"] == "2024 SCC 18"
            assert body["p_passages"][0]["reference"] == "Paragraph 3"
            seen_rpc = True
            return httpx.Response(200, json=document_id)
        if request.url.path == "/rest/v1/legal_research_documents":
            assert seen_rpc
            return httpx.Response(200, json=[{
                "id": document_id,
                "provider": "Indian Kanoon",
                "provider_document_id": "12345",
                "title": "Synthetic judgment",
                "court": "Example court",
                "case_number": None,
                "citation": "2024 SCC 18",
                "judgment_date": "2024-03-12",
                "source_url": "https://indiankanoon.org/doc/12345/",
                "source_authority": "Indian Kanoon (third-party legal database)",
                "completeness_status": "retrieved_from_document_endpoint",
                "retrieved_at": "2024-03-12T00:00:00+00:00",
                "legal_research_passages": [{"count": 1}],
            }])
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    monkeypatch.setattr(supabase_gateway, "_transport", httpx.MockTransport(respond))
    document = LegalResearchDocument(
        provider="Indian Kanoon",
        provider_document_id="12345",
        title="Synthetic judgment",
        court="Example court",
        case_number=None,
        citation="2024 SCC 18",
        judgment_date="2024-03-12",
        source_url="https://indiankanoon.org/doc/12345/",
        source_authority="Indian Kanoon (third-party legal database)",
        metadata={"citation": "2024 SCC 18"},
        retrieved_at="2024-03-12T00:00:00+00:00",
        source_html="<p id='p_3'>Sourced text.</p>",
        full_text="Sourced text.",
        paragraphs=[{"reference": "Paragraph 3", "text": "Sourced text."}],
        completeness_status="retrieved_from_document_endpoint",
    )

    summary = asyncio.run(research_repository.save_document(document, Principal("user-id", "user-session-token")))

    assert summary.id == document_id
    assert summary.passage_count == 1
