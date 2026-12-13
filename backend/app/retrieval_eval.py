from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from .documents import Passage


@dataclass(frozen=True)
class BenchmarkQuery:
    query_id: str
    query: str
    relevant_source_ids: frozenset[str]
    expected_citation: str | None = None


@dataclass(frozen=True)
class RetrievalMetrics:
    recall_at_k: float
    precision_at_k: float
    mean_reciprocal_rank: float
    ndcg_at_k: float
    citation_retrieval_accuracy: float | None
    source_completeness: float
    query_count: int
    k: int


Retriever = Callable[[str, list[Passage], int], list[tuple[Passage, float]]]


def evaluate_retrieval(
    queries: list[BenchmarkQuery],
    passages: list[Passage],
    retriever: Retriever,
    k: int = 5,
) -> RetrievalMetrics:
    if k < 1:
        raise ValueError("k must be at least one")
    if not queries:
        return RetrievalMetrics(0, 0, 0, 0, None, 0, 0, k)
    recall_values: list[float] = []
    precision_values: list[float] = []
    reciprocal_ranks: list[float] = []
    ndcg_values: list[float] = []
    citation_values: list[float] = []
    citations_expected = 0
    complete_sources = 0
    retrieved_count = 0

    for item in queries:
        ranked = retriever(item.query, passages, k)[:k]
        source_ids = [passage.source_id for passage, _ in ranked]
        found = sum(1 for source_id in source_ids if source_id in item.relevant_source_ids)
        recall_values.append(found / len(item.relevant_source_ids) if item.relevant_source_ids else 0.0)
        precision_values.append(found / k)
        rank = next((index for index, source_id in enumerate(source_ids, start=1) if source_id in item.relevant_source_ids), None)
        reciprocal_ranks.append(1 / rank if rank else 0.0)

        dcg = sum(1 / math.log2(index + 1) for index, source_id in enumerate(source_ids, start=1) if source_id in item.relevant_source_ids)
        ideal_relevant = min(len(item.relevant_source_ids), k)
        ideal_dcg = sum(1 / math.log2(index + 1) for index in range(1, ideal_relevant + 1))
        ndcg_values.append(dcg / ideal_dcg if ideal_dcg else 0.0)

        if item.expected_citation is not None:
            citations_expected += 1
            citation_values.append(
                1.0 if any(
                    passage.metadata.get("citation", "").casefold() == item.expected_citation.casefold()
                    for passage, _ in ranked
                ) else 0.0
            )
        for passage, _ in ranked:
            retrieved_count += 1
            if passage.source_id and passage.reference and passage.metadata.get("source_url"):
                complete_sources += 1

    query_count = len(queries)
    return RetrievalMetrics(
        recall_at_k=round(sum(recall_values) / query_count, 4),
        precision_at_k=round(sum(precision_values) / query_count, 4),
        mean_reciprocal_rank=round(sum(reciprocal_ranks) / query_count, 4),
        ndcg_at_k=round(sum(ndcg_values) / query_count, 4),
        citation_retrieval_accuracy=(round(sum(citation_values) / citations_expected, 4) if citations_expected else None),
        source_completeness=round(complete_sources / retrieved_count, 4) if retrieved_count else 0.0,
        query_count=query_count,
        k=k,
    )
