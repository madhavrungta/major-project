import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from . import supabase_gateway
from .auth import Principal
from .documents import ExtractedDocument, Passage
from .schemas import CaseCreate, CaseUpdate


_logger = logging.getLogger(__name__)


def _access_token(principal: Principal) -> str:
    if not principal.access_token:
        raise HTTPException(status_code=401, detail="A signed-in Supabase user is required.")
    return principal.access_token


def _valid_case_id(case_id: str) -> str:
    try:
        return str(uuid.UUID(case_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Case not found.") from error


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    documents = row.get("documents") or []
    results = row.get("verification_results") or []
    document_count = documents[0].get("count", 0) if documents else 0
    result_count = results[0].get("count", 0) if results else 0
    return {
        "id": row["id"],
        "title": row["title"],
        "facts": row.get("facts", ""),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "documents_count": document_count,
        "results_count": result_count,
        "court": row.get("court"),
        "case_number": row.get("case_number"),
        "parties": row.get("parties") or [],
        "jurisdiction": row.get("jurisdiction"),
        "filing_date": row.get("filing_date"),
        "case_stage": row.get("case_stage"),
        "external_references": row.get("external_references") or [],
    }


def _document_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in row.items()
        if key not in {"storage_path", "extracted_text_path"}
    }


def _verification_summary(
    row: dict[str, Any],
    citations_by_claim: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    claim = row.get("claims") or {}
    if isinstance(claim, list):
        claim = claim[0] if claim else {}
    result = {key: value for key, value in row.items() if key != "claims"}
    result["claim_text"] = claim.get("claim_text", "") if isinstance(claim, dict) else ""
    result["verification_status"] = result.pop("status")
    citation = citations_by_claim.get(str(result.get("claim_id", "")))
    if citation:
        citation_status = citation["citation_presence"]
        result["citation_check"] = {
            "submitted_citation": citation["citation_text"],
            "status": citation_status,
            "explanation": (
                "The citation string appears in an uploaded document; this does not verify the authority's existence or citation details."
                if citation_status == "found_in_uploaded_text"
                else "The citation string was not found in extracted uploaded text; external authority databases were not checked."
            ),
        }
    else:
        result["citation_check"] = None
    return result


async def list_cases(principal: Principal) -> list[dict[str, Any]]:
    token = _access_token(principal)
    rows = await supabase_gateway.select(
        "cases",
        {
            "select": "id,title,facts,court,case_number,parties,jurisdiction,filing_date,case_stage,external_references,created_at,updated_at,documents(count),verification_results(count)",
            "order": "updated_at.desc",
        },
        token,
    )
    return [_summary(row) for row in rows]


async def create_case(payload: CaseCreate, principal: Principal) -> dict[str, Any]:
    rows = await supabase_gateway.insert(
        "cases",
        {
            "owner_id": principal.user_id,
            "title": payload.title,
            "facts": payload.facts,
            **payload.model_dump(mode="json", exclude={"title", "facts"}),
        },
        _access_token(principal),
    )
    if not rows:
        raise HTTPException(status_code=502, detail="Supabase did not create the case.")
    return _summary(rows[0])


async def get_case(case_id: str, principal: Principal) -> dict[str, Any]:
    case_id = _valid_case_id(case_id)
    token = _access_token(principal)
    cases = await supabase_gateway.select(
        "cases",
        {
            "select": "id,title,facts,court,case_number,parties,jurisdiction,filing_date,case_stage,external_references,created_at,updated_at",
            "id": f"eq.{case_id}",
            "limit": "1",
        },
        token,
    )
    if not cases:
        raise HTTPException(status_code=404, detail="Case not found.")
    documents = await supabase_gateway.select(
        "documents",
        {
            "select": "id,case_id,original_filename,media_type,file_size,sha256,extraction_status,extraction_message,passage_count,created_at,storage_path,extracted_text_path",
            "case_id": f"eq.{case_id}",
            "order": "created_at.desc",
        },
        token,
    )
    results = await supabase_gateway.select(
        "verification_results",
        {
            "select": "id,case_id,claim_id,status,explanation,sources,scope_note,created_at,claims(claim_text)",
            "case_id": f"eq.{case_id}",
            "order": "created_at.desc",
        },
        token,
    )
    citations = await supabase_gateway.select(
        "citations",
        {
            "select": "claim_id,citation_text,citation_presence",
            "case_id": f"eq.{case_id}",
        },
        token,
    )
    citations_by_claim = {str(citation["claim_id"]): citation for citation in citations}
    case = cases[0]
    return {
        **case,
        "documents_count": len(documents),
        "results_count": len(results),
        "documents": [_document_summary(document) for document in documents],
        "verification_results": [
            _verification_summary(result, citations_by_claim)
            for result in results
        ],
    }


async def update_case(case_id: str, payload: CaseUpdate, principal: Principal) -> dict[str, Any]:
    case_id = _valid_case_id(case_id)
    fields = payload.model_dump(mode="json", exclude_unset=True)
    fields["updated_at"] = datetime.now(UTC).isoformat()
    rows = await supabase_gateway.update("cases", {"id": f"eq.{case_id}"}, fields, _access_token(principal))
    if not rows:
        raise HTTPException(status_code=404, detail="Case not found.")
    return _summary(rows[0])


async def delete_case(case_id: str, principal: Principal) -> dict[str, Any]:
    case_id = _valid_case_id(case_id)
    token = _access_token(principal)
    documents = await supabase_gateway.select(
        "documents",
        {
            "select": "storage_path,extracted_text_path",
            "case_id": f"eq.{case_id}",
        },
        token,
    )
    evidence = await supabase_gateway.select(
        "evidence",
        {"select": "storage_path", "case_id": f"eq.{case_id}"},
        token,
    )
    deleted = await supabase_gateway.delete("cases", {"id": f"eq.{case_id}"}, token)
    if not deleted:
        raise HTTPException(status_code=404, detail="Case not found.")
    object_paths = [
        path
        for document in documents
        for path in (document.get("storage_path"), document.get("extracted_text_path"))
        if path
    ]
    object_paths.extend(path for item in evidence if (path := item.get("storage_path")))
    cleanup_pending = False
    try:
        await supabase_gateway.remove_objects(object_paths, token)
    except HTTPException:
        cleanup_pending = True
        _logger.exception("Supabase case files could not be removed", extra={"case_id": case_id})
    return {"deleted": True, "storage_cleanup_pending": cleanup_pending}


async def upload_document(
    case_id: str,
    document_id: str,
    original_filename: str,
    content: bytes,
    media_type: str,
    sha256: str,
    extracted: ExtractedDocument | None,
    extraction_message: str | None,
    principal: Principal,
) -> dict[str, Any]:
    case = await get_case(case_id, principal)
    case_id = case["id"]
    token = _access_token(principal)
    suffix = original_filename.rsplit(".", 1)[-1].lower()
    original_path = f"{principal.user_id}/{case_id}/{document_id}/original.{suffix}"
    extracted_path = f"{principal.user_id}/{case_id}/{document_id}/extracted.json" if extracted else None
    uploaded_paths: list[str] = []
    try:
        await supabase_gateway.upload_object(original_path, content, media_type, token)
        uploaded_paths.append(original_path)
        if extracted and extracted_path:
            extracted_bytes = json.dumps(
                {
                    "text": extracted.text,
                    "passages": [
                        {"reference": passage.reference, "text": passage.text}
                        for passage in extracted.passages
                    ],
                },
                ensure_ascii=False,
            ).encode("utf-8")
            await supabase_gateway.upload_object(extracted_path, extracted_bytes, "application/json", token)
            uploaded_paths.append(extracted_path)
        rows = await supabase_gateway.insert(
            "documents",
            {
                "case_id": case_id,
                "original_filename": original_filename,
                "storage_path": original_path,
                "extracted_text_path": extracted_path,
                "media_type": media_type,
                "file_size": len(content),
                "sha256": sha256,
                "extraction_status": "extracted" if extracted else "failed",
                "extraction_message": extraction_message,
                "passage_count": len(extracted.passages) if extracted else 0,
            },
            token,
        )
        if not rows:
            raise HTTPException(status_code=502, detail="Supabase did not save the document record.")
    except Exception:
        try:
            await supabase_gateway.remove_objects(uploaded_paths, token)
        except Exception:
            pass
        raise
    return _document_summary(rows[0])


async def document_text(case_id: str, document_id: str, principal: Principal) -> str:
    case_id = _valid_case_id(case_id)
    try:
        document_id = str(uuid.UUID(document_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Document not found.") from error
    token = _access_token(principal)
    rows = await supabase_gateway.select(
        "documents",
        {
            "select": "extracted_text_path,extraction_message",
            "id": f"eq.{document_id}",
            "case_id": f"eq.{case_id}",
            "limit": "1",
        },
        token,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = rows[0].get("extracted_text_path")
    if not path:
        raise HTTPException(status_code=422, detail=rows[0].get("extraction_message") or "No extracted text is available.")
    content = await supabase_gateway.download_object(path, token)
    try:
        payload = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=502, detail="Stored extracted text is invalid.") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
        raise HTTPException(status_code=502, detail="Stored extracted text has an invalid structure.")
    return payload["text"]


async def case_passages(case_id: str, principal: Principal) -> list[tuple[dict[str, Any], Passage]]:
    case_id = _valid_case_id(case_id)
    token = _access_token(principal)
    documents = await supabase_gateway.select(
        "documents",
        {
            "select": "id,original_filename,extraction_status,extraction_message,extracted_text_path",
            "case_id": f"eq.{case_id}",
            "extraction_status": "eq.extracted",
        },
        token,
    )
    available: list[tuple[dict[str, Any], Passage]] = []
    for document in documents:
        path = document.get("extracted_text_path")
        if not path:
            raise HTTPException(status_code=502, detail="An extracted document is missing its Storage reference.")
        content = await supabase_gateway.download_object(path, token)
        try:
            payload = json.loads(content)
            passages = payload["passages"]
            if not isinstance(passages, list):
                raise ValueError("Passages must be a list.")
            for item in passages:
                available.append(
                    (
                        document,
                        Passage(reference=item["reference"], text=item["text"]),
                    )
                )
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise HTTPException(status_code=502, detail="Stored extracted passages are invalid.") from error
    return available


async def save_verification(
    case_id: str,
    claim_text: str,
    citation: str | None,
    result: dict[str, Any],
    principal: Principal,
) -> None:
    case_id = _valid_case_id(case_id)
    await supabase_gateway.rpc(
        "record_claim_review",
        {
            "p_case_id": case_id,
            "p_claim_text": claim_text,
            "p_status": result["verification_status"],
            "p_explanation": result["explanation"],
            "p_sources": result["sources"],
            "p_method": "bm25-and-exact-word-sequence",
            "p_scope_note": result["scope_note"],
            "p_citation": citation,
            "p_citation_presence": result["citation_check"]["status"] if result.get("citation_check") else None,
        },
        _access_token(principal),
    )
