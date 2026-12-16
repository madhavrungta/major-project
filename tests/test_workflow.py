import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import httpx
import pymupdf
import pytest
from docx import Document
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app import config
from backend.app import legal_sources
from backend.app import storage
from backend.app import supabase_gateway


@pytest.fixture(autouse=True)
def _default_local_mode(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "development")
    monkeypatch.setattr(config, "STORAGE_MODE", "local-development")


def test_case_upload_and_verification_flow(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)

    created = client.post(
        "/api/cases",
        json={"title": "Contract review", "facts": "A preliminary research matter."},
    )
    assert created.status_code == 201
    case_id = created.json()["id"]

    source_text = b"Rao v State, (2022) 3 SCC 91. Section 12 applies when the written agreement contains the stated condition."
    uploaded = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("agreement.txt", source_text, "text/plain")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["sha256"] == hashlib.sha256(source_text).hexdigest()
    assert uploaded.json()["extraction_status"] == "extracted"

    exact = client.post(
        f"/api/cases/{case_id}/verify",
        json={
            "claim_text": "Section 12 applies when the written agreement contains the stated condition.",
            "citation": "(2022) 3 SCC 91",
        },
    )
    assert exact.status_code == 201
    assert exact.json()["verification_status"] == "Supported"
    assert exact.json()["sources"][0]["reference"] == "Paragraph 1"
    assert exact.json()["citation_check"]["status"] == "found_in_uploaded_text"

    absent = client.post(
        f"/api/cases/{case_id}/verify",
        json={
            "claim_text": "The Supreme Court ruled that every contract is automatically void.",
            "citation": "AIR 2020 SC 4",
        },
    )
    assert absent.status_code == 201
    assert absent.json()["verification_status"] == "Unable to Verify"
    assert "does not establish that the claim is false" in absent.json()["explanation"]
    assert absent.json()["citation_check"]["status"] == "not_found_in_uploaded_text"

    detail = client.get(f"/api/cases/{case_id}")
    assert detail.status_code == 200
    assert detail.json()["documents_count"] == 1
    assert detail.json()["results_count"] == 2


def test_production_environment_rejects_local_storage(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "production")
    monkeypatch.setattr(config, "STORAGE_MODE", "local-development")
    client = TestClient(app)

    assert client.get("/api/health").json()["status"] == "misconfigured"
    response = client.get("/api/cases")
    assert response.status_code == 503
    assert "must be supabase" in response.json()["detail"]


def test_supabase_case_access_requires_a_valid_user_token(monkeypatch):
    monkeypatch.setattr("backend.app.config.STORAGE_MODE", "supabase")
    monkeypatch.setattr("backend.app.config.SUPABASE_URL", "https://prooftrail.test")
    monkeypatch.setattr("backend.app.config.SUPABASE_PUBLISHABLE_KEY", "test-publishable-key")

    def unexpected_request(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Unauthenticated request reached Supabase: {request.method} {request.url}")

    monkeypatch.setattr(supabase_gateway, "_transport", httpx.MockTransport(unexpected_request))
    client = TestClient(app)

    response = client.get("/api/cases")

    assert response.status_code == 401
    assert response.json()["detail"] == "Sign in to access this case."


def test_external_legal_search_offers_manual_route_without_api_token(monkeypatch):
    monkeypatch.setattr(config, "INDIANKANOON_API_TOKEN", "")
    client = TestClient(app)

    response = client.get("/api/legal/search", params={"query": "defamation"})

    assert response.status_code == 200
    assert response.json()["available"] is False
    assert response.json()["results"] == []
    assert response.json()["manual_search_url"] == "https://indiankanoon.org/search/?formInput=defamation"


def test_external_legal_search_fetches_and_sanitizes_results(monkeypatch):
    monkeypatch.setattr(config, "INDIANKANOON_API_TOKEN", "server-only-test-token")

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Token server-only-test-token"
        assert request.url.params["formInput"] == "defamation doctypes:judgments"
        return httpx.Response(
            200,
            json={
                "found": 1,
                "docs": [
                    {
                        "tid": "123456",
                        "title": "<b>Example Defamation Decision</b>",
                        "docsource": "Supreme Court of India",
                        "headline": "<b>The Court</b> considered <script>alert(1)</script> defamation.",
                    }
                ],
            },
        )

    monkeypatch.setattr(legal_sources, "_transport", httpx.MockTransport(respond))
    client = TestClient(app)

    response = client.get("/api/legal/search", params={"query": "defamation"})

    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result["title"] == "Example Defamation Decision"
    assert result["source"] == "Supreme Court of India"
    assert "<script>" not in result["snippet"]
    assert "alert(1)" not in result["snippet"]
    assert result["url"] == "https://indiankanoon.org/doc/123456/"


def test_external_legal_search_reports_provider_payment_status(monkeypatch):
    monkeypatch.setattr(config, "INDIANKANOON_API_TOKEN", "server-only-test-token")

    def respond(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(402, text="Payment Required")

    monkeypatch.setattr(legal_sources, "_transport", httpx.MockTransport(respond))
    client = TestClient(app)

    response = client.get("/api/legal/search", params={"query": "defamation"})

    assert response.status_code == 502
    assert "HTTP 402" in response.json()["detail"]
    assert "payment" in response.json()["detail"].lower()


def test_upload_rejects_unsupported_extension(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)
    case_id = client.post("/api/cases", json={"title": "Evidence review"}).json()["id"]

    response = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("record.exe", b"not a legal document", "application/octet-stream")},
    )

    assert response.status_code == 415


def test_pdf_and_docx_extraction_keep_source_references(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)
    case_id = client.post("/api/cases", json={"title": "Judgment review"}).json()["id"]

    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "Opening text on page one.")
    pdf.new_page().insert_text((72, 72), "The court recorded the final order on page two.")
    pdf_content = pdf.tobytes()
    pdf.close()
    pdf_upload = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("judgment.pdf", pdf_content, "application/pdf")},
    )
    assert pdf_upload.status_code == 201
    assert pdf_upload.json()["extraction_status"] == "extracted"

    docx_file = Document()
    docx_file.add_paragraph("The tribunal issued a written direction on the filing date.")
    table = docx_file.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "The filing date was 14 March 2024."
    docx_content = BytesIO()
    docx_file.save(docx_content)
    docx_upload = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("directions.docx", docx_content.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert docx_upload.status_code == 201
    assert docx_upload.json()["extraction_status"] == "extracted"

    result = client.post(
        f"/api/cases/{case_id}/verify",
        json={"claim_text": "The court recorded the final order on page two."},
    )
    assert result.status_code == 201
    assert result.json()["sources"][0]["reference"].startswith("Page 2")

    docx_text = client.get(f"/api/cases/{case_id}/documents/{docx_upload.json()['id']}/text")
    assert "written direction" in docx_text.json()["text"]
    assert "filing date was 14 March 2024" in docx_text.json()["text"]


def test_unreadable_pdf_is_retained_with_extraction_error(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)
    case_id = client.post("/api/cases", json={"title": "Unreadable source"}).json()["id"]

    upload = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("broken.pdf", b"not a PDF", "application/pdf")},
    )

    assert upload.status_code == 201
    assert upload.json()["extraction_status"] == "failed"
    assert upload.json()["sha256"] == hashlib.sha256(b"not a PDF").hexdigest()
    text_response = client.get(f"/api/cases/{case_id}/documents/{upload.json()['id']}/text")
    assert text_response.status_code == 422


def test_local_store_transactions_keep_concurrent_writes(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)

    def add_case(index: int) -> None:
        with storage.store_transaction() as data:
            data["cases"].append({"id": str(index), "title": f"Case {index}"})

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(add_case, range(32)))

    saved = storage.read_store()
    assert len(saved["cases"]) == 32


def test_claim_search_is_scoped_to_its_case(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)
    first_case = client.post("/api/cases", json={"title": "First matter"}).json()["id"]
    second_case = client.post("/api/cases", json={"title": "Second matter"}).json()["id"]
    statement = "The written notice was delivered on 14 March 2024."
    upload = client.post(
        f"/api/cases/{first_case}/documents",
        files={"file": ("notice.txt", statement.encode(), "text/plain")},
    )
    assert upload.status_code == 201

    response = client.post(
        f"/api/cases/{second_case}/verify",
        json={"claim_text": statement},
    )

    assert response.status_code == 201
    assert response.json()["verification_status"] == "Unable to Verify"
    assert response.json()["sources"] == []


def test_keyword_overlap_never_turns_a_negation_into_support(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)
    case_id = client.post("/api/cases", json={"title": "Negation check"}).json()["id"]
    source = b"The Court did not grant the appeal because the petition was late."
    client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("order.txt", source, "text/plain")},
    )

    response = client.post(
        f"/api/cases/{case_id}/verify",
        json={"claim_text": "The Court did grant the appeal because the petition was late."},
    )

    assert response.status_code == 201
    assert response.json()["verification_status"] == "Unable to Verify"
    assert response.json()["sources"]


def test_rejects_blank_case_title_and_oversized_upload(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)

    blank_case = client.post("/api/cases", json={"title": "   "})
    assert blank_case.status_code == 422

    case_id = client.post("/api/cases", json={"title": "Size limit"}).json()["id"]
    too_large = b"x" * (15 * 1024 * 1024 + 1)
    response = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("large.txt", too_large, "text/plain")},
    )

    assert response.status_code == 413


def test_case_can_be_updated_and_deleted_with_its_local_files(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.config.DATA_DIR", tmp_path)
    client = TestClient(app)
    created = client.post("/api/cases", json={"title": "Draft", "facts": "Initial facts."}).json()
    case_id = created["id"]
    upload = client.post(
        f"/api/cases/{case_id}/documents",
        files={"file": ("source.txt", b"A source sentence for this matter.", "text/plain")},
    ).json()
    saved_path = tmp_path / storage.read_store()["documents"][0]["upload_path"]
    assert saved_path.exists()

    updated = client.patch(
        f"/api/cases/{case_id}",
        json={"title": "Final review", "facts": "Updated facts."},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Final review"

    deleted = client.delete(f"/api/cases/{case_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["storage_cleanup_pending"] is False
    assert not saved_path.exists()
    assert client.get("/api/cases").json() == []
    assert upload["id"]


def test_supabase_phase_one_uses_user_jwt_and_private_storage(tmp_path, monkeypatch):
    user_id = "e852fb88-0e5a-4c22-a83e-5fdde8d26af6"
    case_id = "94ab05ce-9c8d-4130-a194-75ac61c68078"
    state: dict[str, object] = {"case": None, "document": None, "verification": None, "objects": {}}

    monkeypatch.setattr("backend.app.config.STORAGE_MODE", "supabase")
    monkeypatch.setattr("backend.app.config.SUPABASE_URL", "https://prooftrail.test")
    monkeypatch.setattr("backend.app.config.SUPABASE_PUBLISHABLE_KEY", "test-publishable-key")
    monkeypatch.setattr("backend.app.config.SUPABASE_BUCKET", "prooftrail-private")

    def respond(request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "test-publishable-key"
        if request.url.path == "/auth/v1/user":
            assert request.headers["authorization"] == "Bearer user-access-token"
            return httpx.Response(200, json={"id": user_id, "email": "researcher@example.test"})
        if request.url.path == "/rest/v1/cases" and request.method == "POST":
            payload = json.loads(request.content)
            assert payload["owner_id"] == user_id
            state["case"] = {
                **payload,
                "id": case_id,
                "created_at": "2026-10-27T00:00:00+00:00",
                "updated_at": "2026-10-27T00:00:00+00:00",
            }
            return httpx.Response(201, json=[state["case"]])
        if request.url.path == "/rest/v1/cases" and request.method == "GET":
            row = state["case"]
            if not row:
                return httpx.Response(200, json=[])
            if "documents(count)" in request.url.params.get("select", ""):
                return httpx.Response(200, json=[{**row, "documents": [{"count": int(bool(state['document']))}], "verification_results": [{"count": int(bool(state['verification']))}]}])
            return httpx.Response(200, json=[row])
        if request.url.path == "/rest/v1/documents" and request.method == "POST":
            state["document"] = json.loads(request.content)
            state["document"] = {
                **state["document"],
                "id": "52f25c0c-799d-4305-b9e5-b9df17aecbd5",
                "created_at": "2026-10-27T00:00:00+00:00",
            }
            return httpx.Response(201, json=[state["document"]])
        if request.url.path == "/rest/v1/documents" and request.method == "GET":
            row = state["document"]
            if not row:
                return httpx.Response(200, json=[])
            if request.url.params.get("id", "").startswith("eq."):
                return httpx.Response(200, json=[row])
            return httpx.Response(200, json=[row] if row["extraction_status"] == "extracted" else [])
        if request.url.path == "/rest/v1/verification_results":
            if state["verification"]:
                return httpx.Response(200, json=[state["verification"]])
            return httpx.Response(200, json=[])
        if request.url.path == "/rest/v1/citations":
            return httpx.Response(200, json=[])
        if request.url.path.startswith("/storage/v1/object/prooftrail-private/") and request.method == "POST":
            path = request.url.path.split("/storage/v1/object/prooftrail-private/", 1)[1]
            state["objects"][path] = request.content
            return httpx.Response(200, json={"Key": path})
        if request.url.path.startswith("/storage/v1/object/prooftrail-private/") and request.method == "GET":
            path = request.url.path.split("/storage/v1/object/prooftrail-private/", 1)[1]
            return httpx.Response(200, content=state["objects"][path])
        if request.url.path == "/rest/v1/rpc/record_claim_review":
            payload = json.loads(request.content)
            state["verification"] = {
                "id": "c1372a10-5740-4b6b-83df-74727f51ad85",
                "case_id": case_id,
                "claim_id": "8f62a4a1-005a-4d04-95d2-74855a49a2f2",
                "claim_text": payload["p_claim_text"],
                "status": payload["p_status"],
                "explanation": payload["p_explanation"],
                "sources": payload["p_sources"],
                "scope_note": payload["p_scope_note"],
                "created_at": "2026-10-27T00:00:00+00:00",
                "claims": {"claim_text": payload["p_claim_text"]},
            }
            return httpx.Response(200, json=state["verification"]["id"])
        raise AssertionError(f"Unexpected Supabase request: {request.method} {request.url}")

    monkeypatch.setattr(supabase_gateway, "_transport", httpx.MockTransport(respond))
    client = TestClient(app)
    headers = {"Authorization": "Bearer user-access-token"}

    created = client.post("/api/cases", headers=headers, json={"title": "Remote case"})
    assert created.status_code == 201
    assert created.json()["id"] == case_id

    source_text = b"The order was filed on 12 June 2025."
    uploaded = client.post(
        f"/api/cases/{case_id}/documents",
        headers=headers,
        files={"file": ("order.txt", source_text, "text/plain")},
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["extraction_status"] == "extracted"
    assert len(state["objects"]) == 2

    reviewed = client.post(
        f"/api/cases/{case_id}/verify",
        headers=headers,
        json={"claim_text": "The order was filed on 12 June 2025."},
    )
    assert reviewed.status_code == 201
    assert reviewed.json()["verification_status"] == "Supported"

    detail = client.get(f"/api/cases/{case_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["documents_count"] == 1
    assert detail.json()["results_count"] == 1
