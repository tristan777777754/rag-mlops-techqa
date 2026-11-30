from collections.abc import Sequence
from math import log2


def _top_documents(ranked_doc_ids: Sequence[str], k: int) -> list[str]:
    if k < 1:
        raise ValueError("k must be positive.")
    return list(dict.fromkeys(ranked_doc_ids))[:k]


def recall_at_k(
    ranked_doc_ids: Sequence[str],
    relevant_doc_ids: set[str],
    k: int,
) -> float:
    if not relevant_doc_ids:
        raise ValueError("Recall requires at least one known relevant document.")

    top_k_doc_ids = set(_top_documents(ranked_doc_ids, k))
    hits = top_k_doc_ids & relevant_doc_ids
    return len(hits) / len(relevant_doc_ids)


def reciprocal_rank_at_k(
    ranked_doc_ids: Sequence[str],
    relevant_doc_ids: set[str],
    k: int,
) -> float:
    if not relevant_doc_ids:
        raise ValueError("Reciprocal rank requires a known relevant document.")

    for rank, doc_id in enumerate(_top_documents(ranked_doc_ids, k), start=1):
        if doc_id in relevant_doc_ids:
            return 1 / rank

    return 0.0


def ndcg_at_k(
    ranked_doc_ids: Sequence[str],
    relevant_doc_ids: set[str],
    k: int,
) -> float:
    """Compute nDCG at k with binary document relevance."""
    if not relevant_doc_ids:
        raise ValueError("nDCG requires a known relevant document.")

    dcg = sum(
        1 / log2(rank + 1)
        for rank, doc_id in enumerate(_top_documents(ranked_doc_ids, k), start=1)
        if doc_id in relevant_doc_ids
    )
    ideal_hits = min(k, len(relevant_doc_ids))
    ideal_dcg = sum(1 / log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / ideal_dcg
