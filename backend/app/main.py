import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from . import config, legal_sources, llm, research_repository, storage, supabase_repository
from .auth import Principal, current_principal
from .documents import ExtractionError, Passage, extract_document
from .retrieval import retrieve_hybrid
from .schemas import CaseAnalysisContent, CaseCreate, CaseDetail, CaseSummary, CaseUpdate, ClaimSubmission, DocumentSummary, GroundedCaseAnalysis, LegalSearchResponse, ModelRunSummary, ResearchDocumentDetail, ResearchDocumentIngestRequest, ResearchDocumentSummary, ResearchIngestResult, ResearchPassage, ScenarioAnalysisRequest, VerificationResult
from .verification import evaluate_claim


app = FastAPI(
    title="ProofTrail API",
    version="0.1.0",
    description="Source-grounded case and document review workflows.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
_logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _find_case(data: dict[str, list[dict[str, Any]]], case_id: str) -> dict[str, Any]:
    case = next((item for item in data["cases"] if item["id"] == case_id), None)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return case


def _case_summary(data: dict[str, list[dict[str, Any]]], case: dict[str, Any]) -> dict[str, Any]:
    return {
        **case,
        "documents_count": sum(1 for document in data["documents"] if document["case_id"] == case["id"]),
        "results_count": sum(1 for result in data["verification_results"] if result["case_id"] == case["id"]),
    }


def _document_summary(document: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in document.items() if key not in {"upload_path", "extracted_text_path"}}


@app.get("/api/health")
def health() -> dict[str, Any]:
    configuration_error = config.configuration_error()
    return {
        "status": "misconfigured" if configuration_error else "ok",
        "storage_mode": config.STORAGE_MODE,
        "configuration_error": configuration_error,
        "legal_source_connectors": ["Indian Kanoon"] if config.INDIANKANOON_API_TOKEN else [],
        "ai_provider_configured": config.llm_configured(),
        "semantic_retrieval_configured": config.embeddings_configured(),
        "message": "Claims are searched only against documents uploaded to this case.",
    }


@app.get("/api/legal/search", response_model=LegalSearchResponse)
async def search_legal_judgments(
    query: str = Query(min_length=2, max_length=300),
    principal: Principal = Depends(current_principal),
) -> dict[str, object]:
    if len(query.strip()) < 2:
        raise HTTPException(status_code=422, detail="Search query must contain at least two non-space characters.")
    return await legal_sources.search_indian_judgments(query, principal)


@app.post("/api/legal/judgments/{document_id}/ingest", response_model=ResearchIngestResult)
async def ingest_legal_judgment(
    document_id: str,
    payload: ResearchDocumentIngestRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    if config.STORAGE_MODE != "supabase":
        raise HTTPException(status_code=503, detail="Durable research-library ingestion requires Supabase mode and migration 0003.")
    existing = await research_repository.find_by_provider_id("Indian Kanoon", document_id, principal)
    if existing:
        return ResearchIngestResult(
            document=existing,
            already_saved=True,
            embedding_status="not_requested",
            message="This judgment is already in your private research library; no provider request was made.",
        ).model_dump()
    if payload.create_embeddings and not config.embeddings_configured():
        raise HTTPException(status_code=503, detail="Configure an embedding model before requesting semantic vectors.")
    source_document = await legal_sources.fetch_indian_judgment(document_id, principal)
    vectors = None
    embedding_status = "not_requested"
    message = "Full judgment text and paragraph-aware passages were saved to your private research library."
    if payload.create_embeddings:
        vectors = []
        total_input_tokens: int | None = 0
        try:
            texts = [item["text"] for item in source_document.paragraphs]
            for start in range(0, len(texts), 64):
                batch_vectors, input_tokens = await llm.embed_texts(texts[start : start + 64])
                vectors.extend(batch_vectors)
                if input_tokens is None:
                    total_input_tokens = None
                elif total_input_tokens is not None:
                    total_input_tokens += input_tokens
            embedding_status = "stored"
            message = "Full judgment text, paragraph-aware passages, and semantic vectors were saved to your private research library."
            try:
                await research_repository.record_model_run(
                    principal,
                    task="embedding",
                    provider=config.LLM_PROVIDER,
                    model=config.LLM_EMBEDDING_MODEL,
                    prompt_version=None,
                    input_tokens=total_input_tokens,
                    output_tokens=0,
                    estimated_cost_usd=llm.embedding_cost_estimate(total_input_tokens),
                )
            except Exception:
                _logger.exception("Embedding usage could not be recorded", extra={"provider_document_id": document_id})
        except llm.LLMProviderError:
            embedding_status = "failed"
            message = "Full judgment text was saved, but semantic vectors could not be completed. Retrieval can still use its text and metadata."
            try:
                await research_repository.record_model_run(
                    principal,
                    task="embedding",
                    provider=config.LLM_PROVIDER,
                    model=config.LLM_EMBEDDING_MODEL,
                    prompt_version=None,
                    input_tokens=total_input_tokens,
                    output_tokens=0,
                    estimated_cost_usd=llm.embedding_cost_estimate(total_input_tokens),
                )
            except Exception:
                _logger.exception("Partial embedding usage could not be recorded", extra={"provider_document_id": document_id})
    saved_document = await research_repository.save_document(source_document, principal, vectors)
    if not payload.create_embeddings:
        message += " Semantic vectors were not requested; retrieval will use lexical, citation, and metadata signals."
    return ResearchIngestResult(
        document=saved_document,
        embedding_status=embedding_status,
        message=message,
    ).model_dump()


@app.get("/api/legal/library", response_model=list[ResearchDocumentSummary])
async def list_legal_research(principal: Principal = Depends(current_principal)) -> list[ResearchDocumentSummary]:
    if config.STORAGE_MODE != "supabase":
        return []
    return await research_repository.list_documents(principal)


@app.get("/api/legal/library/{document_id}", response_model=ResearchDocumentDetail)
async def get_legal_research_document(
    document_id: str,
    principal: Principal = Depends(current_principal),
) -> ResearchDocumentDetail:
    if config.STORAGE_MODE != "supabase":
        raise HTTPException(status_code=503, detail="The research library is available in Supabase mode.")
    return await research_repository.get_document(document_id, principal)


@app.get("/api/usage", response_model=list[ModelRunSummary])
async def get_model_usage(principal: Principal = Depends(current_principal)) -> list[ModelRunSummary]:
    if config.STORAGE_MODE != "supabase":
        return []
    return await research_repository.list_model_runs(principal)


def _analysis_source(passage: Passage, score: float) -> ResearchPassage:
    metadata = passage.metadata
    return ResearchPassage(
        id=passage.source_id or "",
        reference=passage.reference,
        text=passage.text,
        source_url=metadata.get("source_url", ""),
        title=metadata.get("title", "Source document"),
        citation=metadata.get("citation") or None,
        court=metadata.get("court") or None,
        judgment_date=metadata.get("judgment_date") or None,
        retrieval_score=score,
    )


@app.post("/api/cases/{case_id}/analyze", response_model=GroundedCaseAnalysis)
async def analyze_case_scenario(
    case_id: str,
    payload: ScenarioAnalysisRequest,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    if config.STORAGE_MODE != "supabase":
        raise HTTPException(status_code=503, detail="Grounded analysis requires authenticated Supabase mode for private sources and usage tracking.")
    if not config.llm_configured():
        raise HTTPException(status_code=503, detail="Configure an LLM provider URL, API key, and model in the backend environment before analyzing.")
    case = await supabase_repository.get_case(case_id, principal)
    passages = await research_repository.search_passages(principal)
    if payload.include_case_documents:
        for index, (document, passage) in enumerate(await supabase_repository.case_passages(case["id"], principal)):
            passages.append(
                Passage(
                    reference=passage.reference,
                    text=passage.text,
                    source_id=f"upload:{document.get('id', 'unknown')}:{index}",
                    metadata={
                        "title": str(document.get("original_filename", "Uploaded case document")),
                        "source_url": "",
                        "citation": "",
                        "court": "",
                        "judgment_date": "",
                        "provider": "case_upload",
                    },
                )
            )
    query = " ".join(part for part in (case.get("facts", ""), payload.scenario) if part)
    query_vector = None
    semantic_limitation: str | None = None
    if config.embeddings_configured() and any(passage.embedding for passage in passages):
        try:
            vectors, input_tokens = await llm.embed_texts([query])
            query_vector = vectors[0]
            await research_repository.record_model_run(
                principal,
                task="embedding",
                provider=config.LLM_PROVIDER,
                model=config.LLM_EMBEDDING_MODEL,
                prompt_version=None,
                input_tokens=input_tokens,
                output_tokens=0,
                estimated_cost_usd=llm.embedding_cost_estimate(input_tokens),
                case_id=case["id"],
            )
        except llm.LLMProviderError:
            semantic_limitation = "Semantic query embedding was unavailable for this run; retrieval used lexical, citation, and metadata signals."
    ranked = retrieve_hybrid(query, passages, limit=payload.max_sources, query_embedding=query_vector)
    retrieval_mode = "hybrid" if query_vector is not None and any(passage.embedding for passage, _ in ranked) else "lexical_metadata"
    selected_sources = [_analysis_source(passage, score) for passage, score in ranked]
    source_payload = [source.model_dump(exclude={"retrieval_score"}) for source in selected_sources]
    system_prompt = (
        "You are a source-grounded legal research assistant for Indian law. You are not a lawyer and must not present "
        "allegations as facts. Use only the user scenario and source passages provided. Do not invent statutes, cases, "
        "citations, paragraph numbers, court hierarchy, legal status, or later treatment. The source passages may be "
        "incomplete or third-party reproductions. If sources are insufficient, say so and list missing facts. Distinguish "
        "confirmed facts from allegations and assumptions. Give plausible arguments for both sides, with uncertainty. "
        "Do not assume a judgment is binding, current, or good law unless the supplied sources establish that. "
        "Return one JSON object with exactly these keys: summary, confirmed_facts, allegations_or_assumptions, missing_facts, "
        "legal_issues, arguments_for_claimant, arguments_for_respondent, unresolved_questions, citations, limitations. "
        "Each point is {text, source_ids}; each issue is {issue, why_it_matters, source_ids}; each citation is "
        "{source_id, supports}. Use only source IDs in the supplied context. Do not cite outside knowledge. If no source "
        "supports a point, leave source_ids empty and state the limitation. Do not give a confidence score."
    )
    user_prompt = json.dumps(
        {
            "case_title": case.get("title"),
            "case_facts": case.get("facts", ""),
            "user_scenario": payload.scenario,
            "retrieved_sources": source_payload,
        },
        ensure_ascii=False,
    )
    try:
        provider_result = await llm.chat_json(system_prompt, user_prompt)
    except llm.LLMProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    try:
        analysis = CaseAnalysisContent.model_validate(provider_result.content)
    except Exception as error:
        _logger.warning("LLM output did not match the analysis schema", extra={"case_id": case["id"]})
        raise HTTPException(status_code=502, detail="The model response did not match the required legal analysis structure. Retry the request.") from error
    valid_ids = {source.id for source in selected_sources}
    cited_ids = {citation.source_id for citation in analysis.citations}
    for points in (
        analysis.confirmed_facts,
        analysis.allegations_or_assumptions,
        analysis.missing_facts,
        analysis.arguments_for_claimant,
        analysis.arguments_for_respondent,
        analysis.unresolved_questions,
    ):
        cited_ids.update(source_id for point in points for source_id in point.source_ids)
    cited_ids.update(source_id for issue in analysis.legal_issues for source_id in issue.source_ids)
    if not cited_ids.issubset(valid_ids):
        raise HTTPException(status_code=502, detail="The model referenced a source that was not supplied. Retry the request.")
    limitations = list(analysis.limitations)
    if semantic_limitation:
        limitations.append(semantic_limitation)
    if not selected_sources:
        limitations.append("No stored legal or uploaded source passages matched this scenario, so the analysis has no cited research material.")
    if provider_result.estimated_cost_usd is None:
        limitations.append("Token usage was recorded, but no cost estimate is available because provider pricing rates are not configured.")
    try:
        await research_repository.record_model_run(
            principal,
            task="scenario_analysis",
            provider=provider_result.provider,
            model=provider_result.model,
            prompt_version=llm.PROMPT_VERSION,
            input_tokens=provider_result.input_tokens,
            output_tokens=provider_result.output_tokens,
            estimated_cost_usd=provider_result.estimated_cost_usd,
            case_id=case["id"],
            used_fallback=provider_result.used_fallback,
        )
    except Exception:
        _logger.exception("Model usage could not be recorded", extra={"case_id": case["id"]})
        limitations.append("Model usage could not be saved to the account history.")
    response_payload = analysis.model_dump()
    response_payload.update(
        {
            "limitations": limitations,
            "source_references": selected_sources,
            "retrieval_mode": retrieval_mode,
            "provider": provider_result.provider,
            "model": provider_result.model,
            "used_fallback": provider_result.used_fallback,
            "prompt_version": llm.PROMPT_VERSION,
            "input_tokens": provider_result.input_tokens,
            "output_tokens": provider_result.output_tokens,
            "estimated_cost_usd": provider_result.estimated_cost_usd,
        }
    )
    return GroundedCaseAnalysis(**response_payload).model_dump()


@app.get("/api/cases", response_model=list[CaseSummary])
async def list_cases(principal: Principal = Depends(current_principal)) -> list[dict[str, Any]]:
    if config.STORAGE_MODE == "supabase":
        return await supabase_repository.list_cases(principal)
    data = storage.read_store()
    return [_case_summary(data, case) for case in sorted(data["cases"], key=lambda item: item["created_at"], reverse=True)]


@app.post("/api/cases", response_model=CaseSummary, status_code=status.HTTP_201_CREATED)
async def create_case(
    payload: CaseCreate,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    if config.STORAGE_MODE == "supabase":
        return await supabase_repository.create_case(payload, principal)
    timestamp = _now()
    case = {
        "id": str(uuid.uuid4()),
        "title": payload.title.strip(),
        "facts": payload.facts.strip(),
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    with storage.store_transaction() as data:
        data["cases"].append(case)
    return _case_summary(data, case)


@app.get("/api/cases/{case_id}", response_model=CaseDetail)
async def get_case(case_id: str, principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    if config.STORAGE_MODE == "supabase":
        return await supabase_repository.get_case(case_id, principal)
    data = storage.read_store()
    case = _find_case(data, case_id)
    return {
        **_case_summary(data, case),
        "documents": [
            _document_summary(document)
            for document in data["documents"]
            if document["case_id"] == case_id
        ],
        "verification_results": [
            result for result in data["verification_results"] if result["case_id"] == case_id
        ],
    }


@app.patch("/api/cases/{case_id}", response_model=CaseSummary)
async def update_case(
    case_id: str,
    payload: CaseUpdate,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    if config.STORAGE_MODE == "supabase":
        return await supabase_repository.update_case(case_id, payload, principal)
    with storage.store_transaction() as data:
        case = _find_case(data, case_id)
        updates = payload.model_dump(exclude_unset=True)
        if updates.get("title") is not None:
            case["title"] = updates["title"]
        if updates.get("facts") is not None:
            case["facts"] = updates["facts"]
        case["updated_at"] = _now()
    return _case_summary(data, case)


@app.delete("/api/cases/{case_id}")
async def delete_case(case_id: str, principal: Principal = Depends(current_principal)) -> dict[str, Any]:
    if config.STORAGE_MODE == "supabase":
        return await supabase_repository.delete_case(case_id, principal)
    with storage.store_transaction() as data:
        case = _find_case(data, case_id)
        related_documents = [document for document in data["documents"] if document["case_id"] == case_id]
        files = [
            path
            for document in related_documents
            for path in (document.get("upload_path"), document.get("extracted_text_path"))
            if path
        ]
        data["cases"] = [item for item in data["cases"] if item["id"] != case_id]
        data["documents"] = [item for item in data["documents"] if item["case_id"] != case_id]
        data["verification_results"] = [item for item in data["verification_results"] if item["case_id"] != case_id]
    cleanup_pending = False
    for relative_path in files:
        try:
            storage.remove_file(relative_path)
        except OSError:
            cleanup_pending = True
            _logger.exception("Local case file could not be removed", extra={"case_id": case_id})
    return {"deleted": bool(case), "storage_cleanup_pending": cleanup_pending}


@app.post("/api/cases/{case_id}/documents", response_model=DocumentSummary, status_code=status.HTTP_201_CREATED)
async def upload_document(
    case_id: str,
    file: UploadFile = File(...),
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    if config.STORAGE_MODE == "supabase":
        await supabase_repository.get_case(case_id, principal)
    else:
        _find_case(storage.read_store(), case_id)
    original_filename = Path(file.filename or "upload").name
    extension = Path(original_filename).suffix.lower()
    if extension not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Upload a PDF, DOCX, TXT, or Markdown file.")
    content = await file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 15 MB upload limit.")
    document_id = str(uuid.uuid4())
    extraction_status = "extracted"
    extraction_message = None
    extracted = None
    try:
        extracted = await run_in_threadpool(extract_document, original_filename, content)
    except ExtractionError as error:
        extraction_status = "failed"
        extraction_message = str(error)
    except Exception:
        _logger.exception("Document extraction failed", extra={"document_id": document_id})
        extraction_status = "failed"
        extraction_message = "The original file was stored, but text extraction failed unexpectedly."
    sha256 = hashlib.sha256(content).hexdigest()
    if config.STORAGE_MODE == "supabase":
        return await supabase_repository.upload_document(
            case_id,
            document_id,
            original_filename,
            content,
            file.content_type or "application/octet-stream",
            sha256,
            extracted if extraction_status == "extracted" else None,
            extraction_message,
            principal,
        )
    upload_path = storage.write_upload(document_id, extension, content)
    extracted_text_path = None
    if extracted:
        try:
            extracted_text_path = storage.write_extracted_document(document_id, extracted)
        except OSError:
            _logger.exception("Extracted text could not be saved", extra={"document_id": document_id})
            extraction_status = "failed"
            extraction_message = "The original file was stored, but extracted text could not be saved."
    document = {
        "id": document_id,
        "case_id": case_id,
        "original_filename": original_filename,
        "media_type": file.content_type or "application/octet-stream",
        "file_size": len(content),
        "sha256": sha256,
        "extraction_status": extraction_status,
        "extraction_message": extraction_message,
        "passage_count": len(extracted.passages) if extracted and extraction_status == "extracted" else 0,
        "upload_path": upload_path,
        "extracted_text_path": extracted_text_path,
        "created_at": _now(),
    }
    try:
        with storage.store_transaction() as current_data:
            current_case = _find_case(current_data, case_id)
            current_data["documents"].append(document)
            current_case["updated_at"] = _now()
    except Exception as error:
        upload_full_path = config.DATA_DIR / upload_path
        if upload_full_path.exists():
            upload_full_path.unlink()
        if extracted_text_path:
            extracted_full_path = config.DATA_DIR / extracted_text_path
            if extracted_full_path.exists():
                extracted_full_path.unlink()
        raise HTTPException(status_code=500, detail="The file could not be added to the case record.") from error
    return _document_summary(document)


@app.get("/api/cases/{case_id}/documents/{document_id}/text")
async def get_document_text(
    case_id: str,
    document_id: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, str]:
    if config.STORAGE_MODE == "supabase":
        return {"text": await supabase_repository.document_text(case_id, document_id, principal)}
    data = storage.read_store()
    _find_case(data, case_id)
    document = next(
        (item for item in data["documents"] if item["id"] == document_id and item["case_id"] == case_id),
        None,
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if not document["extracted_text_path"]:
        raise HTTPException(status_code=422, detail=document["extraction_message"] or "No extracted text is available.")
    try:
        text, _ = storage.read_extracted_document(document["extracted_text_path"])
    except (OSError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=500, detail="Extracted text is unavailable.") from error
    return {"text": text}


@app.post("/api/cases/{case_id}/verify", response_model=VerificationResult, status_code=status.HTTP_201_CREATED)
async def verify_claim(
    case_id: str,
    payload: ClaimSubmission,
    principal: Principal = Depends(current_principal),
) -> dict[str, Any]:
    if config.STORAGE_MODE == "supabase":
        case = await supabase_repository.get_case(case_id, principal)
        available_passages = await supabase_repository.case_passages(case["id"], principal)
        normalized_case_id = case["id"]
    else:
        data = storage.read_store()
        case = _find_case(data, case_id)
        normalized_case_id = case_id
        available_passages = []
        for document in data["documents"]:
            if document["case_id"] != case_id or not document["extracted_text_path"]:
                continue
            try:
                _, passages = storage.read_extracted_document(document["extracted_text_path"])
            except (OSError, RuntimeError, ValueError):
                continue
            available_passages.extend((document, passage) for passage in passages)
    result = evaluate_claim(normalized_case_id, payload.claim_text, payload.citation, available_passages)
    if config.STORAGE_MODE == "supabase":
        await supabase_repository.save_verification(
            normalized_case_id,
            payload.claim_text,
            payload.citation,
            result,
            principal,
        )
    else:
        with storage.store_transaction() as current_data:
            current_case = _find_case(current_data, case_id)
            current_data["verification_results"].append(result)
            current_case["updated_at"] = _now()
    return result
