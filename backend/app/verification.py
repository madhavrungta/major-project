import uuid
from datetime import UTC, datetime
from typing import Any

from .documents import Passage
from .retrieval import normalized_text, retrieve


def evaluate_claim(
    case_id: str,
    claim_text: str,
    citation: str | None,
    available_passages: list[tuple[dict[str, Any], Passage]],
) -> dict[str, Any]:
    ranked = retrieve(claim_text, [passage for _, passage in available_passages])
    passage_to_document = {id(passage): document for document, passage in available_passages}
    claim_normalized = normalized_text(claim_text)
    exact_matches = [
        (document, passage)
        for document, passage in available_passages
        if claim_normalized and f" {claim_normalized} " in f" {normalized_text(passage.text)} "
    ][:5]
    ranked_scores = {id(passage): score for passage, score in ranked}
    ranked_sources = [(passage_to_document[id(passage)], passage) for passage, _ in ranked]
    exact_ids = {id(passage) for _, passage in exact_matches}
    selected_sources = exact_matches + [
        (document, passage)
        for document, passage in ranked_sources
        if id(passage) not in exact_ids
    ]
    sources = [
        {
            "document_id": document["id"],
            "document_name": document["original_filename"],
            "reference": passage.reference,
            "text": passage.text,
            "retrieval_score": ranked_scores.get(id(passage), 1.0 if id(passage) in exact_ids else 0.0),
        }
        for document, passage in selected_sources
    ]

    if exact_matches:
        verification_status = "Supported"
        explanation = "The submitted wording appears in the same sequence of words in an uploaded source passage (case, punctuation, and whitespace ignored). This is a text-match check, not an assessment of the legal proposition's meaning or current validity."
        scope_note = "This check compares only this case's uploaded documents. External judgment searches are separate and do not affect this result."
    else:
        verification_status = "Unable to Verify"
        if sources:
            explanation = "Related passages were retrieved by keyword relevance, but the local baseline cannot determine whether they support or contradict the legal proposition."
        else:
            explanation = "No relevant passage was found in the text extracted from this case's uploaded documents. This does not establish that the claim is false."
        scope_note = "This check compares only this case's uploaded documents. External judgment searches are separate and do not affect this result."

    citation_check = None
    normalized_citation = normalized_text(citation or "")
    if normalized_citation:
        citation_found = any(
            f" {normalized_citation} " in f" {normalized_text(passage.text)} "
            for _, passage in available_passages
        )
        citation_check = {
            "submitted_citation": citation or "",
            "status": "found_in_uploaded_text" if citation_found else "not_found_in_uploaded_text",
            "explanation": (
                "The citation string appears in an uploaded document; this does not verify the authority's existence or citation details."
                if citation_found
                else "The citation string was not found in extracted uploaded text; external authority databases were not checked."
            ),
        }

    return {
        "id": str(uuid.uuid4()),
        "case_id": case_id,
        "claim_text": claim_text,
        "verification_status": verification_status,
        "explanation": explanation,
        "scope_note": scope_note,
        "sources": sources,
        "citation_check": citation_check,
        "created_at": datetime.now(UTC).isoformat(),
    }
