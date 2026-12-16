import hashlib
import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app import config, legal_sources, llm, supabase_gateway
from backend.app.llm import ChatResult
from backend.app.main import app


@pytest.fixture(autouse=True)
def _default_local_mode(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "development")
    monkeypatch.setattr(config, "STORAGE_MODE", "local-development")


def _png_bytes(width: int = 24, height: int = 16, extra_tail: bytes = b"") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color=(24, 48, 80)).save(buffer, format="PNG")
    return buffer.getvalue() + extra_tail


def _wav_bytes() -> bytes:
    return b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80\x3e\x00\x00\x00\x7d\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"


def _enable_public_research(monkeypatch) -> None:
    monkeypatch.setattr(config, "PUBLIC_RESEARCH_ENABLED", True)
    monkeypatch.setattr(config, "PUBLIC_SOURCE_TERMS_CONFIRMED", True)
    monkeypatch.setattr(config, "INDIANKANOON_API_TOKEN", "ik-test-token")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://model.test/v1")
    monkeypatch.setattr(config, "LLM_API_KEY", "llm-test-key")
    monkeypatch.setattr(config, "LLM_MODEL", "test-model")
    monkeypatch.setattr(config, "SUPABASE_URL", "https://supabase.test")
    monkeypatch.setattr(config, "SUPABASE_PUBLISHABLE_KEY", "sb-publishable-test")
    monkeypatch.setattr(config, "PUBLIC_RESEARCH_HASH_KEY", "a" * 64)
    monkeypatch.setattr(config, "LLM_INPUT_COST_PER_1K_USD", "0.001")
    monkeypatch.setattr(config, "LLM_OUTPUT_COST_PER_1K_USD", "0.002")


def test_public_research_disabled_by_default(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_RESEARCH_ENABLED", False)
    response = TestClient(app).post(
        "/api/public/research",
        json={"question": "What are the principles of contractual damages in India?"},
    )
    assert response.status_code == 503
    assert "Public research is disabled" in response.json()["detail"]


def test_public_research_enforces_quota_and_migration_0004_gate(monkeypatch):
    _enable_public_research(monkeypatch)

    def missing_rpc(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"code": "PGRST202"})

    monkeypatch.setattr(supabase_gateway, "_transport", httpx.MockTransport(missing_rpc))
    missing = TestClient(app).post(
        "/api/public/research",
        json={"question": "What is the scope of Section 73 of the Contract Act?"},
    )
    assert missing.status_code == 503
    assert "migration 0004" in missing.json()["detail"]

    def exhausted_rpc(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=False)

    monkeypatch.setattr(supabase_gateway, "_transport", httpx.MockTransport(exhausted_rpc))
    exhausted = TestClient(app).post(
        "/api/public/research",
        json={"question": "What is the scope of Section 73 of the Contract Act?"},
    )
    assert exhausted.status_code == 429


def test_public_research_grounds_findings_and_discards_unverified_citations(monkeypatch):
    _enable_public_research(monkeypatch)
    seen_paths: list[str] = []

    def supabase_respond(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        assert request.url.path == "/rest/v1/rpc/consume_public_research_quota"
        assert "authorization" not in {k.lower() for k in request.headers.keys()}
        return httpx.Response(200, json=True)

    def ik_respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/":
            return httpx.Response(
                200,
                json={
                    "found": 1,
                    "docs": [
                        {
                            "tid": "9001",
                            "title": "Public Precedent Case",
                            "docsource": "Supreme Court of India",
                            "headline": "Duty of care and contractual damages.",
                        }
                    ],
                },
            )
        if request.url.path == "/doc/9001/":
            return httpx.Response(
                200,
                json={
                    "title": "Public Precedent Case",
                    "court": "Supreme Court of India",
                    "citation": "2024 SCC 101",
                    "date": "2024-02-10",
                    "doc": '<p id="p_1">Damages require proof of foreseeable loss under Section 73.</p>',
                },
            )
        raise AssertionError(f"Unexpected IK path: {request.url.path}")

    async def fake_chat(*_args, **_kwargs) -> ChatResult:
        return ChatResult(
            content={
                "findings": [
                    {"text": "Supported finding tied to paragraph 1.", "citations": ["9001:1"]},
                    {"text": "Hallucinated finding with fake source.", "citations": ["9999:99"]},
                    {"text": "Uncited finding.", "citations": []},
                ]
            },
            provider="test-llm",
            model="test-model",
            used_fallback=False,
            input_tokens=100,
            output_tokens=50,
            estimated_cost_usd=0.0002,
        )

    monkeypatch.setattr(supabase_gateway, "_transport", httpx.MockTransport(supabase_respond))
    monkeypatch.setattr(legal_sources, "_transport", httpx.MockTransport(ik_respond))
    monkeypatch.setattr(llm, "chat_json", fake_chat)

    response = TestClient(app).post(
        "/api/public/research",
        json={
            "question": "How does Section 73 treat foreseeable loss?",
            "conversation": [{"role": "user", "text": "Contract damages question"}],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert len(body["findings"]) == 1
    assert body["findings"][0]["text"] == "Supported finding tied to paragraph 1."
    assert body["findings"][0]["citations"][0]["source_id"] == "9001:1"
    assert body["findings"][0]["citations"][0]["source_url"] == "https://indiankanoon.org/doc/9001/"
    assert all("/cases" not in path and "/evidence" not in path for path in seen_paths)


def test_case_metadata_and_timeline_revisions_and_provenance(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    client = TestClient(app)

    created = client.post(
        "/api/cases",
        json={
            "title": "Bridge Collapse Inquiry",
            "facts": "Structural failure alleged on 20 August 2026.",
            "court": "High Court of Delhi",
            "case_number": "WP(C) 1042/2026",
            "parties": ["State", "Contractor Ltd"],
            "jurisdiction": "Delhi",
            "filing_date": "2026-09-01",
            "case_stage": "Notice issued",
            "external_references": ["https://example.test/order/1"],
        },
    )
    assert created.status_code == 201
    case_id = created.json()["id"]
    assert created.json()["court"] == "High Court of Delhi"
    assert created.json()["parties"] == ["State", "Contractor Ltd"]

    bad_external = client.post(
        f"/api/cases/{case_id}/timeline",
        json={
            "event_date": "2026-09-10",
            "title": "Official order",
            "source_type": "official",
        },
    )
    assert bad_external.status_code == 422

    added = client.post(
        f"/api/cases/{case_id}/timeline",
        json={
            "event_date": "2026-09-10",
            "title": "First hearing",
            "description": "Adjourned for counter affidavit.",
            "source_type": "manual",
            "source_label": "Advocate diary",
            "reminder_at": "2026-09-20T10:00:00+05:30",
        },
    )
    assert added.status_code == 201
    event_id = added.json()["id"]

    invalid_patch = client.patch(
        f"/api/cases/{case_id}/timeline/{event_id}",
        json={"source_type": "official"},
    )
    assert invalid_patch.status_code == 422

    updated = client.patch(
        f"/api/cases/{case_id}/timeline/{event_id}",
        json={
            "title": "First hearing — revised",
            "reminder_completed_at": "2026-09-20T12:00:00Z",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "First hearing — revised"

    revisions = client.get(f"/api/cases/{case_id}/timeline/{event_id}/revisions")
    assert revisions.status_code == 200
    assert len(revisions.json()) == 1
    assert revisions.json()[0]["before_snapshot"]["title"] == "First hearing"
    assert revisions.json()[0]["after_snapshot"]["title"] == "First hearing — revised"


def test_evidence_intake_ocr_audio_contextual_review_and_audit_export(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://model.test/v1")
    monkeypatch.setattr(config, "LLM_API_KEY", "llm-test-key")
    monkeypatch.setattr(config, "LLM_MODEL", "test-model")
    monkeypatch.setattr(config, "TRANSCRIPTION_MODEL", "whisper-test")
    client = TestClient(app)

    case_id = client.post(
        "/api/cases",
        json={"title": "Bridge Site Evidence", "facts": "Notice board on site stated closure from 18 August 2026."},
    ).json()["id"]

    # Reject disguised non-PNG file signature
    spoofed = client.post(
        f"/api/cases/{case_id}/evidence",
        files={"file": ("fake.png", b"not actually a png", "image/png")},
    )
    assert spoofed.status_code == 415

    # Upload real PNG with an embedded c2pa byte marker
    png_data = _png_bytes(40, 20, extra_tail=b"c2pa-marker-demo")
    uploaded = client.post(
        f"/api/cases/{case_id}/evidence",
        files={"file": ("site_notice.png", png_data, "image/png")},
    )
    assert uploaded.status_code == 201
    evidence_id = uploaded.json()["id"]
    assert uploaded.json()["sha256"] == hashlib.sha256(png_data).hexdigest()
    assert uploaded.json()["metadata"]["image"]["width"] == 40
    assert uploaded.json()["metadata"]["content_credentials_marker_detected"] is True
    assert uploaded.json()["metadata"]["content_credentials_verification"] == "not_available"
    assert uploaded.json()["metadata"]["ai_generation_assessment"]["status"] == "not_assessed"

    # Download original preserves exact bytes and records custody
    downloaded = client.get(f"/api/cases/{case_id}/evidence/{evidence_id}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == png_data

    # OCR extraction (mocked pytesseract executable & path resolution)
    import pytesseract
    from backend.app import evidence_processing

    monkeypatch.setattr(evidence_processing, "resolve_tesseract_cmd", lambda: "tesseract")
    monkeypatch.setattr(pytesseract, "image_to_string", lambda _img: "BRIDGE CLOSED FROM 18 AUGUST 2026")
    extracted = client.post(
        f"/api/cases/{case_id}/evidence/{evidence_id}/extract",
        json={"consent_to_external_processing": False},
    )
    assert extracted.status_code == 200
    assert extracted.json()["extraction_status"] == "extracted"
    assert extracted.json()["metadata"]["extraction_method"] == "local_tesseract_ocr"

    # Contextual review requires consent, then grounds against source IDs
    no_consent = client.post(
        f"/api/cases/{case_id}/evidence/{evidence_id}/contextual-review",
        json={"consent_to_external_processing": False},
    )
    assert no_consent.status_code == 400

    async def fake_context_chat(*_args, **_kwargs) -> ChatResult:
        return ChatResult(
            content={
                "summary": "The extracted notice text aligns with the stated closure date.",
                "summary_source_ids": [f"evidence:{evidence_id}:1", "fake-source"],
                "matched_details": [
                    {"text": "Notice mentions closure from 18 August 2026.", "source_ids": [f"evidence:{evidence_id}:1", "case-description:1"]},
                    {"text": "Ungrounded detail should be dropped.", "source_ids": ["nonexistent"]},
                ],
                "conflicting_or_unclear_details": [],
                "missing_context": ["GPS coordinates and original camera metadata are absent."],
                "next_steps": ["Verify when the signboard was installed on site."],
                "limitations": [],
            },
            provider="test-llm",
            model="test-model",
            used_fallback=False,
            input_tokens=50,
            output_tokens=40,
            estimated_cost_usd=None,
        )

    monkeypatch.setattr(llm, "chat_json", fake_context_chat)
    review = client.post(
        f"/api/cases/{case_id}/evidence/{evidence_id}/contextual-review",
        json={"consent_to_external_processing": True},
    )
    assert review.status_code == 200
    review_json = review.json()
    assert review_json["summary_source_ids"] == [f"evidence:{evidence_id}:1"]
    assert len(review_json["matched_details"]) == 1
    assert "nonexistent" not in json.dumps(review_json)

    # Audio evidence requires explicit consent before transcription
    wav_upload = client.post(
        f"/api/cases/{case_id}/evidence",
        files={"file": ("statement.wav", _wav_bytes(), "audio/wav")},
    )
    assert wav_upload.status_code == 201
    wav_id = wav_upload.json()["id"]

    audio_no_consent = client.post(
        f"/api/cases/{case_id}/evidence/{wav_id}/extract",
        json={"consent_to_external_processing": False},
    )
    assert audio_no_consent.status_code == 400

    async def fake_transcribe(_filename: str, _content: bytes, _media_type: str):
        return ("Site supervisor reported cracks on 19 August.", "test-llm", "whisper-test")

    monkeypatch.setattr(llm, "transcribe_audio", fake_transcribe)
    audio_extracted = client.post(
        f"/api/cases/{case_id}/evidence/{wav_id}/extract",
        json={"consent_to_external_processing": True},
    )
    assert audio_extracted.status_code == 200
    assert audio_extracted.json()["extraction_status"] == "extracted"

    # Audit export includes manifest and records exported custody event
    audit = client.get(f"/api/cases/{case_id}/audit-export")
    assert audit.status_code == 200
    manifest = audit.json()
    assert manifest["format"] == "prooftrail-case-audit-v1"
    assert len(manifest["evidence"]) == 2
    actions = [event["action"] for event in manifest["evidence"][0]["custody"]]
    assert actions == ["uploaded", "downloaded", "extracted", "reviewed", "exported"]


def test_supabase_mode_protects_private_case_and_evidence_routes(monkeypatch):
    monkeypatch.setattr(config, "STORAGE_MODE", "supabase")
    monkeypatch.setattr(config, "SUPABASE_URL", "https://supabase.test")
    monkeypatch.setattr(config, "SUPABASE_PUBLISHABLE_KEY", "sb-publishable-test")
    client = TestClient(app)

    case_id = "00000000-0000-0000-0000-000000000001"
    evidence_id = "00000000-0000-0000-0000-000000000002"
    for method, path in [
        ("GET", f"/api/cases/{case_id}/timeline"),
        ("GET", f"/api/cases/{case_id}/evidence"),
        ("GET", f"/api/cases/{case_id}/evidence/{evidence_id}/download"),
        ("GET", f"/api/cases/{case_id}/audit-export"),
    ]:
        response = client.request(method, path)
        assert response.status_code == 401


def test_scanned_pdf_uses_ocr_fallback_when_available(tmp_path, monkeypatch):
    import pymupdf
    from backend.app import evidence_processing

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(evidence_processing, "ocr_configured", lambda: True)
    monkeypatch.setattr(evidence_processing, "local_ocr", lambda _content: "Scanned notice paragraph text.")

    pdf = pymupdf.open()
    page = pdf.new_page(width=200, height=100)
    page.insert_image(page.rect, stream=_png_bytes(100, 50))
    pdf_bytes = pdf.tobytes()
    pdf.close()

    client = TestClient(app)
    case_id = client.post("/api/cases", json={"title": "Scanned PDF Matter"}).json()["id"]
    uploaded = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("scanned.pdf", pdf_bytes, "application/pdf")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["extraction_status"] == "extracted"
    assert uploaded.json()["passage_count"] == 1

    text_resp = client.get(f"/api/cases/{case_id}/documents/{uploaded.json()['id']}/text")
    assert text_resp.status_code == 200
    assert "Scanned notice paragraph text." in text_resp.json()["text"]
