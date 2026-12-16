from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from . import supabase_gateway
from .auth import Principal
from .schemas import TimelineEventCreate, TimelineEventUpdate


def _token(principal: Principal) -> str:
    if not principal.access_token:
        raise HTTPException(status_code=401, detail="A signed-in Supabase user is required.")
    return principal.access_token


def _uuid(value: str, label: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as error:
        raise HTTPException(status_code=404, detail=f"{label} not found.") from error


async def list_timeline(case_id: str, principal: Principal) -> list[dict[str, Any]]:
    case_id = _uuid(case_id, "Case")
    return await supabase_gateway.select(
        "case_timeline_events",
        {
            "select": "id,case_id,event_date,title,description,source_type,source_url,source_label,observed_at,reminder_at,reminder_completed_at,created_at,updated_at",
            "case_id": f"eq.{case_id}",
            "order": "event_date.desc,created_at.desc",
        },
        _token(principal),
    )


async def create_timeline_event(
    case_id: str, payload: TimelineEventCreate, principal: Principal
) -> dict[str, Any]:
    case_id = _uuid(case_id, "Case")
    rows = await supabase_gateway.insert(
        "case_timeline_events",
        {
            **payload.model_dump(mode="json"),
            "case_id": case_id,
            "created_by": principal.user_id,
        },
        _token(principal),
    )
    if not rows:
        raise HTTPException(status_code=502, detail="The timeline event was not saved.")
    return rows[0]


async def update_timeline_event(
    case_id: str, event_id: str, payload: TimelineEventUpdate, principal: Principal
) -> dict[str, Any]:
    case_id = _uuid(case_id, "Case")
    event_id = _uuid(event_id, "Timeline event")
    fields = payload.model_dump(mode="json", exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="Provide at least one timeline update.")
    token = _token(principal)
    if "source_type" in fields or "source_url" in fields:
        existing = await supabase_gateway.select(
            "case_timeline_events",
            {"select": "id,source_type,source_url", "id": f"eq.{event_id}", "case_id": f"eq.{case_id}", "limit": "1"},
            token,
        )
        if not existing:
            raise HTTPException(status_code=404, detail="Timeline event not found.")
        next_source_type = fields.get("source_type", existing[0].get("source_type", "manual"))
        next_source_url = fields.get("source_url", existing[0].get("source_url"))
        if next_source_type != "manual" and not next_source_url:
            raise HTTPException(status_code=422, detail="External timeline events need a source URL.")
    fields["updated_at"] = datetime.now(UTC).isoformat()
    rows = await supabase_gateway.update(
        "case_timeline_events",
        {"id": f"eq.{event_id}", "case_id": f"eq.{case_id}"},
        fields,
        token,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Timeline event not found.")
    return rows[0]


async def timeline_revisions(case_id: str, event_id: str, principal: Principal) -> list[dict[str, Any]]:
    case_id = _uuid(case_id, "Case")
    event_id = _uuid(event_id, "Timeline event")
    return await supabase_gateway.select(
        "case_timeline_revisions",
        {
            "select": "id,event_id,actor_id,changed_at,before_snapshot,after_snapshot",
            "case_id": f"eq.{case_id}",
            "event_id": f"eq.{event_id}",
            "order": "changed_at.desc",
        },
        _token(principal),
    )


async def list_evidence(case_id: str, principal: Principal) -> list[dict[str, Any]]:
    case_id = _uuid(case_id, "Case")
    rows = await supabase_gateway.select(
        "evidence",
        {
            "select": "id,case_id,original_filename,media_type,file_size,sha256,metadata,extraction_status,created_at,updated_at",
            "case_id": f"eq.{case_id}",
            "order": "created_at.desc",
        },
        _token(principal),
    )
    return rows


async def upload_evidence(
    case_id: str,
    evidence_id: str,
    owner_id: str,
    filename: str,
    media_type: str,
    content: bytes,
    sha256: str,
    metadata: dict[str, Any],
    principal: Principal,
) -> dict[str, Any]:
    case_id = _uuid(case_id, "Case")
    token = _token(principal)
    suffix = filename.rsplit(".", 1)[-1].lower()
    path = f"{owner_id}/{case_id}/evidence/{evidence_id}/original.{suffix}"
    await supabase_gateway.upload_object(path, content, media_type, token)
    try:
        saved_id = await supabase_gateway.rpc(
            "record_evidence_upload",
            {
                "p_evidence_id": evidence_id,
                "p_case_id": case_id,
                "p_filename": filename,
                "p_storage_path": path,
                "p_media_type": media_type,
                "p_file_size": len(content),
                "p_sha256": sha256,
                "p_metadata": metadata,
            },
            token,
        )
    except Exception:
        try:
            existing = await supabase_gateway.select(
                "evidence", {"select": "id", "id": f"eq.{evidence_id}", "limit": "1"}, token
            )
            if not existing:
                await supabase_gateway.remove_objects([path], token)
        except Exception:
            pass
        raise
    if not isinstance(saved_id, str):
        raise HTTPException(status_code=502, detail="Supabase did not save the evidence and custody record.")
    rows = await supabase_gateway.select(
        "evidence",
        {"select": "id,case_id,original_filename,media_type,file_size,sha256,metadata,extraction_status,created_at,updated_at", "id": f"eq.{evidence_id}", "limit": "1"},
        token,
    )
    if not rows:
        raise HTTPException(status_code=502, detail="Supabase did not return the saved evidence record.")
    return rows[0]


async def get_evidence(case_id: str, evidence_id: str, principal: Principal) -> dict[str, Any]:
    case_id = _uuid(case_id, "Case")
    evidence_id = _uuid(evidence_id, "Evidence")
    rows = await supabase_gateway.select(
        "evidence",
        {
            "select": "id,case_id,original_filename,storage_path,media_type,file_size,sha256,metadata,extraction_status,extracted_text,created_at,updated_at",
            "id": f"eq.{evidence_id}",
            "case_id": f"eq.{case_id}",
            "limit": "1",
        },
        _token(principal),
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Evidence not found.")
    return rows[0]


async def download_evidence(case_id: str, evidence_id: str, principal: Principal) -> tuple[dict[str, Any], bytes]:
    item = await get_evidence(case_id, evidence_id, principal)
    token = _token(principal)
    content = await supabase_gateway.download_object(item["storage_path"], token)
    await supabase_gateway.insert(
        "evidence_custody_events",
        {
            "evidence_id": item["id"], "case_id": item["case_id"], "actor_id": principal.user_id,
            "action": "downloaded", "detail": {"sha256": item["sha256"]},
        },
        token,
    )
    return item, content


async def save_evidence_extraction(
    case_id: str,
    evidence_id: str,
    text: str,
    method: str,
    principal: Principal,
) -> dict[str, Any]:
    current = await get_evidence(case_id, evidence_id, principal)
    token = _token(principal)
    saved_id = await supabase_gateway.rpc(
        "record_evidence_extraction",
        {"p_evidence_id": current["id"], "p_case_id": current["case_id"], "p_text": text, "p_method": method},
        token,
    )
    if not isinstance(saved_id, str):
        raise HTTPException(status_code=502, detail="Supabase did not save the extraction and custody record.")
    return await get_evidence(case_id, evidence_id, principal)


async def list_evidence_custody(
    case_id: str, evidence_id: str, principal: Principal
) -> list[dict[str, Any]]:
    case_id = _uuid(case_id, "Case")
    evidence_id = _uuid(evidence_id, "Evidence")
    return await supabase_gateway.select(
        "evidence_custody_events",
        {
            "select": "id,evidence_id,action,detail,occurred_at",
            "case_id": f"eq.{case_id}",
            "evidence_id": f"eq.{evidence_id}",
            "order": "occurred_at.asc",
        },
        _token(principal),
    )


async def record_evidence_review(
    case_id: str,
    evidence_id: str,
    review: dict[str, Any],
    provider: str,
    model: str,
    prompt_version: str,
    principal: Principal,
) -> None:
    case_id = _uuid(case_id, "Case")
    evidence_id = _uuid(evidence_id, "Evidence")
    token = _token(principal)
    saved_id = await supabase_gateway.rpc(
        "record_evidence_analysis",
        {
            "p_evidence_id": evidence_id,
            "p_metadata": {"provider": provider, "model": model, "prompt_version": prompt_version},
            "p_methods": ["consented-source-grounded-contextual-review"],
            "p_findings": review,
            "p_limitations": review.get("limitations", []),
            "p_provenance_status": "not_checked",
        },
        token,
    )
    if not isinstance(saved_id, str):
        raise HTTPException(status_code=502, detail="Supabase did not save the contextual review and custody event.")


async def list_evidence_reviews(
    case_id: str, evidence_id: str, principal: Principal
) -> list[dict[str, Any]]:
    case_id = _uuid(case_id, "Case")
    evidence_id = _uuid(evidence_id, "Evidence")
    return await supabase_gateway.select(
        "evidence_analyses",
        {
            "select": "id,evidence_id,metadata,methods,findings,limitations,provenance_status,created_at",
            "evidence_id": f"eq.{evidence_id}",
            "order": "created_at.desc",
        },
        _token(principal),
    )


async def record_evidence_export(case_id: str, evidence_id: str, principal: Principal) -> None:
    case_id = _uuid(case_id, "Case")
    evidence_id = _uuid(evidence_id, "Evidence")
    await supabase_gateway.insert(
        "evidence_custody_events",
        {
            "evidence_id": evidence_id,
            "case_id": case_id,
            "actor_id": principal.user_id,
            "action": "exported",
            "detail": {"format": "json-audit-manifest"},
        },
        _token(principal),
    )
