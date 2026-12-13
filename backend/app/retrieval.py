import math
import re
from collections import Counter
from typing import Sequence

from .documents import Passage


_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it",
    "of", "on", "or", "that", "the", "their", "this", "to", "was", "were", "with",
}

_LEGAL_QUERY_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "defamation": ("libel", "slander", "reputation"),
    "negligence": ("duty of care", "reasonable care", "breach of duty"),
    "contract": ("agreement", "breach", "consideration"),
    "custody": ("detention", "arrest"),
    "employment": ("service", "dismissal", "termination"),
}


def terms(text: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE)
        if token not in _STOP_WORDS
    ]


def normalized_text(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold(), flags=re.UNICODE))


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return max(0.0, dot / (left_norm * right_norm))


def retrieve(query: str, passages: list[Passage], limit: int = 5) -> list[tuple[Passage, float]]:
    query_terms = set(terms(query))
    if not query_terms or not passages:
        return []
    tokenized = [terms(passage.text) for passage in passages]
    lengths = [len(tokens) for tokens in tokenized]
    average_length = sum(lengths) / len(lengths) if lengths else 0
    document_frequency = Counter(term for document_terms in tokenized for term in set(document_terms))
    scores: list[tuple[Passage, float]] = []
    for passage, document_terms, length in zip(passages, tokenized, lengths):
        frequencies = Counter(document_terms)
        score = 0.0
        for term in query_terms:
            frequency = frequencies[term]
            if frequency == 0:
                continue
            inverse_frequency = math.log(1 + (len(passages) - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5))
            denominator = frequency + 1.5 * (1 - 0.75 + 0.75 * length / (average_length or 1))
            score += inverse_frequency * frequency * 2.5 / denominator
        if score > 0:
            scores.append((passage, score))
    scores.sort(key=lambda item: item[1], reverse=True)
    maximum = scores[0][1] if scores else 0
    return [(passage, round(score / maximum, 4)) for passage, score in scores[:limit]] if maximum else []


def retrieve_hybrid(
    query: str,
    passages: list[Passage],
    limit: int = 8,
    query_embedding: Sequence[float] | None = None,
) -> list[tuple[Passage, float]]:
    """Rank passages with lexical, semantic, exact citation and metadata signals.

    Semantic scores are used only when the caller supplies a query vector and the
    passage has a compatible stored vector. No model is selected or called here.
    """
    if not passages or limit <= 0:
        return []
    expanded_query = " ".join(
        [query, *(synonym for term in terms(query) for synonym in _LEGAL_QUERY_EXPANSIONS.get(term, ()))]
    )
    lexical = {id(passage): score for passage, score in retrieve(expanded_query, passages, len(passages))}
    normalized_query = normalized_text(query)
    query_tokens = set(terms(query))
    ranked: list[tuple[Passage, float]] = []
    for passage in passages:
        metadata_text = " ".join(passage.metadata.values())
        combined_text = f"{passage.text} {metadata_text}"
        normalized_passage = normalized_text(combined_text)
        metadata_tokens = set(terms(metadata_text))
        lexical_score = lexical.get(id(passage), 0.0)
        semantic_score = (
            cosine_similarity(query_embedding, passage.embedding)
            if query_embedding is not None and passage.embedding is not None
            else 0.0
        )
        phrase_score = 1.0 if len(normalized_query) >= 8 and normalized_query in normalized_passage else 0.0
        metadata_score = len(query_tokens & metadata_tokens) / len(query_tokens) if query_tokens else 0.0
        citation_score = 1.0 if _citation_in_query(query, metadata_text) else 0.0
        score = (
            0.50 * lexical_score
            + 0.30 * semantic_score
            + 0.12 * metadata_score
            + 0.08 * max(phrase_score, citation_score)
        )
        if score > 0:
            ranked.append((passage, round(score, 4)))
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked[:limit]


def _citation_in_query(query: str, metadata_text: str) -> bool:
    citation_patterns = (
        r"\b\d{4}\s+SCC\s+\d{1,4}\b",
        r"\bAIR\s+\d{4}\s+[A-Z]{2,}\s+\d{1,5}\b",
        r"\b\d{4}\s+SCR\s+\(?\d{1,3}\)?\s+\d{1,5}\b",
        r"\b\d{4}\s+Cri\s*LJ\s+\d{1,5}\b",
    )
    citations = [
        citation
        for pattern in citation_patterns
        for citation in re.findall(pattern, query, flags=re.IGNORECASE)
    ]
    normalized_metadata = normalized_text(metadata_text)
    return any(normalized_text(citation) in normalized_metadata for citation in citations)
