from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException

from . import supabase_gateway
from .auth import Principal
from .documents import Passage
from .legal_sources import LegalResearchDocument
from .schemas import ModelRunSummary, ResearchDocumentDetail, ResearchDocumentSummary, ResearchPassage


def _token(principal: Principal) -> str:
    if not principal.access_token:
        raise HTTPException(status_code=401, detail="Sign in to save legal research.")
    return principal.access_token


def _valid_id(document_id: str) -> str:
    try:
        return str(uuid.UUID(document_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Legal research document not found.") from error


def _passage_count(row: dict[str, Any]) -> int:
    relation = row.get("legal_research_passages") or []
    if relation and isinstance(relation[0], dict):
        if "count" in relation[0]:
            return int(relation[0].get("count", 0))
        return len(relation)
    return 0


def _summary(row: dict[str, Any]) -> ResearchDocumentSummary:
    return ResearchDocumentSummary(
        id=str(row["id"]),
        provider=str(row["provider"]),
        provider_document_id=str(row["provider_document_id"]),
        title=str(row["title"]),
        court=row.get("court"),
        case_number=row.get("case_number"),
        citation=row.get("citation"),
        judgment_date=row.get("judgment_date"),
        source_url=str(row["source_url"]),
        source_authority=str(row["source_authority"]),
        completeness_status=str(row["completeness_status"]),
        retrieved_at=row["retrieved_at"],
        passage_count=_passage_count(row),
    )


async def find_by_provider_id(
    provider: str,
    provider_document_id: str,
    principal: Principal,
) -> ResearchDocumentSummary | None:
    rows = await supabase_gateway.select(
        "legal_research_documents",
        {
            "select": "id,provider,provider_document_id,title,court,case_number,citation,judgment_date,source_url,source_authority,completeness_status,retrieved_at,legal_research_passages(count)",
            "provider": f"eq.{provider}",
            "provider_document_id": f"eq.{provider_document_id}",
            "limit": "1",
        },
        _token(principal),
    )
    return _summary(rows[0]) if rows else None


async def save_document(
    document: LegalResearchDocument,
    principal: Principal,
    embeddings: list[list[float] | None] | None = None,
) -> ResearchDocumentSummary:
    token = _token(principal)
    source_size = len(document.source_html.encode("utf-8"))
    if source_size > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="The judgment exceeds the 5 MB research-library limit.")
    if len(document.paragraphs) > 5000:
        raise HTTPException(status_code=413, detail="The judgment contains too many text blocks for one ingestion.")
    passages = []
    for index, passage in enumerate(document.paragraphs):
        embedding = embeddings[index] if embeddings and index < len(embeddings) else None
        passages.append({**passage, "embedding": embedding})
    result = await supabase_gateway.rpc(
        "store_legal_research_document",
        {
            "p_provider": document.provider,
            "p_provider_document_id": document.provider_document_id,
            "p_title": document.title,
            "p_court": document.court,
            "p_case_number": document.case_number,
            "p_citation": document.citation,
            "p_judgment_date": document.judgment_date,
            "p_source_url": document.source_url,
            "p_source_authority": document.source_authority,
            "p_metadata": document.metadata,
            "p_source_html": document.source_html,
            "p_full_text": document.full_text,
            "p_completeness_status": document.completeness_status,
            "p_retrieved_at": document.retrieved_at,
            "p_passages": passages,
        },
        token,
    )
    document_id = str(result).strip('"') if result is not None else ""
    _valid_id(document_id)
    rows = await supabase_gateway.select(
        "legal_research_documents",
        {
            "select": "id,provider,provider_document_id,title,court,case_number,citation,judgment_date,source_url,source_authority,completeness_status,retrieved_at,legal_research_passages(count)",
            "id": f"eq.{document_id}",
            "limit": "1",
        },
        token,
    )
    if not rows:
        raise HTTPException(status_code=502, detail="Supabase did not return the saved research document.")
    return _summary(rows[0])


async def list_documents(principal: Principal) -> list[ResearchDocumentSummary]:
    rows = await supabase_gateway.select(
        "legal_research_documents",
        {
            "select": "id,provider,provider_document_id,title,court,case_number,citation,judgment_date,source_url,source_authority,completeness_status,retrieved_at,legal_research_passages(count)",
            "order": "retrieved_at.desc",
            "limit": "500",
        },
        _token(principal),
    )
    return [_summary(row) for row in rows]


async def get_document(document_id: str, principal: Principal) -> ResearchDocumentDetail:
    document_id = _valid_id(document_id)
    token = _token(principal)
    rows = await supabase_gateway.select(
        "legal_research_documents",
        {
            "select": "id,provider,provider_document_id,title,court,case_number,citation,judgment_date,source_url,source_authority,completeness_status,retrieved_at,full_text,legal_research_passages(id,paragraph_reference,passage_text)",
            "id": f"eq.{document_id}",
            "limit": "1",
        },
        token,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Legal research document not found.")
    row = rows[0]
    summary = _summary(row)
    passages = [
        ResearchPassage(
            id=str(item["id"]),
            reference=str(item["paragraph_reference"]),
            text=str(item["passage_text"]),
            source_url=summary.source_url,
            title=summary.title,
            citation=summary.citation,
            court=summary.court,
            judgment_date=summary.judgment_date,
        )
        for item in row.get("legal_research_passages", [])
    ]
    return ResearchDocumentDetail(**summary.model_dump(), full_text=str(row.get("full_text", "")), passages=passages)


async def search_passages(principal: Principal, limit: int = 2500) -> list[Passage]:
    rows = await supabase_gateway.select(
        "legal_research_passages",
        {
            "select": "id,paragraph_reference,passage_text,embedding,legal_research_documents!inner(title,citation,court,judgment_date,source_url,provider)",
            "order": "document_id.asc,ordinal.asc",
            "limit": str(limit),
        },
        _token(principal),
    )
    passages: list[Passage] = []
    for row in rows:
        document = row.get("legal_research_documents") or {}
        if isinstance(document, list):
            document = document[0] if document else {}
        raw_embedding = row.get("embedding")
        embedding: list[float] | None = None
        if isinstance(raw_embedding, list):
            try:
                embedding = [float(value) for value in raw_embedding]
            except (TypeError, ValueError):
                embedding = None
        metadata = {
            key: str(document.get(key) or "")
            for key in ("title", "citation", "court", "judgment_date", "source_url", "provider")
        }
        passages.append(
            Passage(
                reference=str(row["paragraph_reference"]),
                text=str(row["passage_text"]),
                source_id=str(row["id"]),
                embedding=embedding,
                metadata=metadata,
            )
        )
    return passages


async def record_model_run(
    principal: Principal,
    *,
    task: str,
    provider: str,
    model: str,
    prompt_version: str | None,
    input_tokens: int | None,
    output_tokens: int | None,
    estimated_cost_usd: float | None,
    case_id: str | None = None,
    used_fallback: bool = False,
) -> None:
    await supabase_gateway.insert(
        "model_runs",
        {
            "owner_id": principal.user_id,
            "case_id": case_id,
            "task": task,
            "provider": provider,
            "model": model,
            "prompt_version": prompt_version,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_usd": estimated_cost_usd,
            "used_fallback": used_fallback,
        },
        _token(principal),
    )


async def list_model_runs(principal: Principal) -> list[ModelRunSummary]:
    rows = await supabase_gateway.select(
        "model_runs",
        {
            "select": "id,task,provider,model,prompt_version,input_tokens,output_tokens,estimated_cost_usd,used_fallback,created_at",
            "order": "created_at.desc",
            "limit": "50",
        },
        _token(principal),
    )
    return [ModelRunSummary(**row) for row in rows]
