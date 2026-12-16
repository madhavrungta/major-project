from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from typing import Protocol
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException

from . import config
from .auth import Principal
from .documents import ExtractedDocument, passages_from_paragraphs
from .schemas import LegalSearchResponse


_transport: httpx.AsyncBaseTransport | None = None
_MAX_DOCUMENT_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class LegalResearchDocument:
    provider: str
    provider_document_id: str
    title: str
    court: str | None
    case_number: str | None
    citation: str | None
    judgment_date: str | None
    source_url: str
    source_authority: str
    metadata: dict[str, object]
    retrieved_at: str
    source_html: str
    full_text: str
    paragraphs: list[dict[str, str]]
    completeness_status: str

    def as_dict(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "provider_document_id": self.provider_document_id,
            "title": self.title,
            "court": self.court,
            "case_number": self.case_number,
            "citation": self.citation,
            "judgment_date": self.judgment_date,
            "source_url": self.source_url,
            "source_authority": self.source_authority,
            "metadata": self.metadata,
            "retrieved_at": self.retrieved_at,
            "source_html": self.source_html,
            "full_text": self.full_text,
            "paragraphs": self.paragraphs,
            "completeness_status": self.completeness_status,
        }


class LegalSourceAdapter(Protocol):
    name: str

    async def search(self, query: str, principal: Principal) -> dict[str, object]: ...

    async def fetch_document(self, document_id: str, principal: Principal) -> LegalResearchDocument: ...


class _BlockTextParser(HTMLParser):
    _BLOCK_TAGS = {"p", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}
    _BOUNDARY_TAGS = _BLOCK_TAGS | {"div", "section", "article", "header", "footer", "main"}
    _HIDDEN_TAGS = {"script", "style", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[str | None, str]] = []
        self.all_text: list[str] = []
        self._current: list[str] = []
        self._current_reference: str | None = None
        self._inside_block = False
        self._hidden_depth = 0

    @staticmethod
    def _reference(attrs: list[tuple[str, str | None]]) -> str | None:
        attributes = {key: value or "" for key, value in attrs}
        for value in (attributes.get("data-paragraph") or "", attributes.get("id") or "", attributes.get("name") or ""):
            match = re.fullmatch(r"(?:p|para|paragraph)[_-]?(\d+)", value.strip(), flags=re.IGNORECASE)
            if match:
                return f"Paragraph {int(match.group(1))}"
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._HIDDEN_TAGS:
            self._hidden_depth += 1
            return
        if self._hidden_depth:
            return
        if tag in self._BOUNDARY_TAGS:
            self.all_text.append("\n")
        if tag in self._BLOCK_TAGS:
            self._flush()
            self._inside_block = True
            self._current_reference = self._reference(attrs)
        elif tag == "br":
            self._append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._HIDDEN_TAGS and self._hidden_depth:
            self._hidden_depth -= 1
            return
        if tag in self._BOUNDARY_TAGS:
            self.all_text.append("\n")
        if tag in self._BLOCK_TAGS:
            self._flush()
            self._inside_block = False

    def handle_data(self, data: str) -> None:
        if self._hidden_depth:
            return
        self.all_text.append(data)
        self._append(data)

    def _append(self, value: str) -> None:
        if self._inside_block:
            self._current.append(value)

    def _flush(self) -> None:
        text = " ".join(" ".join(self._current).split())
        if text:
            self.blocks.append((self._current_reference, text))
        self._current = []
        self._current_reference = None


def _plain_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    parser = _BlockTextParser()
    parser.feed(value)
    if parser._inside_block:
        parser._flush()
    if parser.blocks:
        return "\n\n".join(text for _, text in parser.blocks)
    return re.sub(r"[ \t]+", " ", "".join(parser.all_text)).strip()


def _manual_search_url(query: str) -> str:
    return f"https://indiankanoon.org/search/?{urlencode({'formInput': query})}"


def _source_paragraphs(document_html: str) -> ExtractedDocument:
    parser = _BlockTextParser()
    parser.feed(document_html)
    if parser._inside_block:
        parser._flush()
    blocks = parser.blocks
    if not blocks:
        text = re.sub(r"[ \t]+", " ", "".join(parser.all_text)).strip()
        if not text:
            raise HTTPException(status_code=502, detail="Indian Kanoon returned a document with no readable text.")
        # Preserve explicit paragraph labels if present; never invent legal paragraph numbers.
        lines = [line.strip() for line in re.split(r"\n+", text) if line.strip()]
        split_lines = [piece.strip() for line in lines for piece in re.split(r"(?<!\S)(?=\(\d{1,4}\)\s)", line) if piece.strip()]
        blocks = [(None, value) for value in split_lines]
    paragraphs: list[tuple[str, str]] = []
    for index, (reference, text) in enumerate(blocks, start=1):
        match = re.match(r"^\((\d{1,4})\)\s+", text)
        label = reference or (f"Paragraph {int(match.group(1))}" if match else f"Text block {index}")
        paragraphs.append((label, text))
    return passages_from_paragraphs(paragraphs, limit=1800)


def _as_optional_string(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = _plain_text(value).strip()
    return normalized or None


def _date_string(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = _plain_text(value).strip()
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        pass
    for pattern in ("%d-%m-%Y", "%d/%m/%Y", "%B %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw, pattern).date().isoformat()
        except ValueError:
            continue
    return None


async def _get_json(url: str, params: dict[str, str]) -> dict[str, object]:
    if not config.INDIANKANOON_API_TOKEN:
        raise HTTPException(status_code=503, detail="Indian Kanoon API access is not configured.")
    try:
        async with httpx.AsyncClient(
            timeout=config.INDIANKANOON_SEARCH_TIMEOUT_SECONDS,
            transport=_transport,
        ) as client:
            response = await client.get(
                url,
                params=params,
                headers={
                    "Authorization": f"Token {config.INDIANKANOON_API_TOKEN}",
                    "Accept": "application/json",
                },
            )
    except httpx.TimeoutException as error:
        raise HTTPException(status_code=504, detail="Indian Kanoon timed out. Retry the request.") from error
    except httpx.RequestError as error:
        raise HTTPException(status_code=503, detail="Indian Kanoon could not be reached.") from error
    if response.status_code in {401, 403}:
        raise HTTPException(
            status_code=502,
            detail=f"Indian Kanoon denied this request (HTTP {response.status_code}). Check the token and account access.",
        )
    if response.status_code == 402:
        raise HTTPException(
            status_code=502,
            detail="Indian Kanoon returned HTTP 402. Check whether this account needs payment, credits, or an API-plan change.",
        )
    if response.status_code == 429:
        raise HTTPException(status_code=503, detail="Indian Kanoon rate-limited this request. Try again later.")
    if not response.is_success:
        raise HTTPException(
            status_code=502,
            detail=f"Indian Kanoon returned HTTP {response.status_code}. Check its API status and account access.",
        )
    if len(response.content) > _MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="The returned judgment exceeds the 5 MB ingestion limit.")
    try:
        payload = response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="Indian Kanoon returned invalid JSON.") from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="Indian Kanoon returned an invalid document response.")
    return payload


class IndianKanoonAdapter:
    name = "Indian Kanoon"

    async def search(self, query: str, principal: Principal) -> dict[str, object]:
        del principal  # Route authentication is required; the provider token stays server-side.
        normalized_query = " ".join(query.split())
        manual_url = _manual_search_url(normalized_query)
        base_response: dict[str, object] = {
            "provider": self.name,
            "query": normalized_query,
            "found_count": None,
            "results": [],
            "manual_search_url": manual_url,
        }
        if not config.INDIANKANOON_API_TOKEN:
            return LegalSearchResponse(
                available=False,
                **base_response,
                message="External case search is not configured. Use the manual search link or configure an Indian Kanoon API token.",
            ).model_dump()
        payload = await _get_json(
            f"{config.INDIANKANOON_API_BASE_URL}/search/",
            {"formInput": f"{normalized_query} doctypes:judgments", "pagenum": "0", "maxpages": "1"},
        )
        raw_documents = payload.get("docs", [])
        if not isinstance(raw_documents, list):
            raise HTTPException(status_code=502, detail="Indian Kanoon returned an invalid result list.")
        results: list[dict[str, str]] = []
        for document in raw_documents[:5]:
            if not isinstance(document, dict):
                continue
            document_id = str(document.get("tid", ""))
            if not re.fullmatch(r"\d{1,20}", document_id):
                continue
            results.append(
                {
                    "id": document_id,
                    "title": _plain_text(document.get("title")) or "Untitled judgment",
                    "source": _plain_text(document.get("docsource")) or "Indian Kanoon legal database",
                    "snippet": _plain_text(document.get("headline")),
                    "url": f"https://indiankanoon.org/doc/{document_id}/",
                }
            )
        try:
            found_count = int(payload.get("found", len(results)))
        except (TypeError, ValueError):
            found_count = len(results)
        return LegalSearchResponse(
            available=True,
            **{**base_response, "found_count": found_count, "results": results},
            message=(
                "Search results are case leads. Open and review the retrieved judgment before relying on it."
                if results
                else "No matching judgments were returned for this query."
            ),
        ).model_dump()

    async def fetch_document(self, document_id: str, principal: Principal) -> LegalResearchDocument:
        del principal
        if not re.fullmatch(r"\d{1,20}", document_id):
            raise HTTPException(status_code=422, detail="The Indian Kanoon document id must contain digits only.")
        payload = await _get_json(f"{config.INDIANKANOON_API_BASE_URL}/doc/{document_id}/", {})
        source_html = payload.get("doc")
        if not isinstance(source_html, str) or not source_html.strip():
            raise HTTPException(status_code=502, detail="Indian Kanoon did not return the judgment text.")
        extracted = _source_paragraphs(source_html)
        title = _plain_text(payload.get("title")) or "Untitled judgment"
        court = _as_optional_string(payload.get("court"))
        case_number = _as_optional_string(payload.get("caseNumber") or payload.get("case_number"))
        citation = _as_optional_string(payload.get("citation") or payload.get("cite"))
        metadata = {
            key: payload[key]
            for key in ("docsource", "date", "caseNumber", "citation", "cite", "bench", "author", "citeList", "citedbyList")
            if key in payload and isinstance(payload[key], (str, int, float, list, dict, type(None)))
        }
        return LegalResearchDocument(
            provider=self.name,
            provider_document_id=document_id,
            title=title,
            court=court,
            case_number=case_number,
            citation=citation,
            judgment_date=_date_string(payload.get("date") or payload.get("judgment_date")),
            source_url=f"https://indiankanoon.org/doc/{document_id}/",
            source_authority="Indian Kanoon (third-party legal database)",
            metadata=metadata,
            retrieved_at=datetime.now(UTC).isoformat(),
            source_html=source_html,
            full_text=extracted.text,
            paragraphs=[
                {"reference": passage.reference, "text": passage.text}
                for passage in extracted.passages
            ],
            completeness_status="retrieved_from_document_endpoint",
        )


_ADAPTERS: dict[str, LegalSourceAdapter] = {"indian_kanoon": IndianKanoonAdapter()}


def get_adapter(provider: str) -> LegalSourceAdapter:
    adapter = _ADAPTERS.get(provider)
    if adapter is None:
        raise HTTPException(status_code=404, detail="The requested legal source provider is not available.")
    return adapter


async def search_indian_judgments(query: str, principal: Principal) -> dict[str, object]:
    return await get_adapter("indian_kanoon").search(query, principal)


async def fetch_indian_judgment(document_id: str, principal: Principal) -> LegalResearchDocument:
    return await get_adapter("indian_kanoon").fetch_document(document_id, principal)
