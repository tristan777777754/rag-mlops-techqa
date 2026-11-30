from math import log2

import pytest

from techqa_rag.evaluation.retrieval_metrics import (
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank_at_k,
)


def test_recall_at_5_counts_known_relevant_documents():
    ranked_doc_ids = ["doc_a", "doc_b"]
    relevant_doc_ids = {"doc_a", "doc_c"}

    assert recall_at_k(ranked_doc_ids, relevant_doc_ids, k=5) == 0.5


def test_recall_at_5_excludes_relevant_document_at_rank_6():
    ranked_doc_ids = ["a", "b", "c", "d", "e", "f"]
    relevant_doc_ids = {"f"}

    assert recall_at_k(ranked_doc_ids, relevant_doc_ids, k=5) == 0.0


def test_reciprocal_rank_uses_first_relevant_document():
    ranked_doc_ids = ["a", "b", "c", "d"]
    relevant_doc_ids = {"c", "d"}

    assert reciprocal_rank_at_k(ranked_doc_ids, relevant_doc_ids, k=10) == 1 / 3


def test_ndcg_discounts_relevant_documents_at_lower_ranks():
    expected = (1 / log2(4) + 1 / log2(5)) / (1 + 1 / log2(3))

    assert ndcg_at_k(["a", "b", "c", "d"], {"c", "d"}, k=10) == pytest.approx(expected)


@pytest.mark.parametrize("metric", [recall_at_k, reciprocal_rank_at_k, ndcg_at_k])
def test_metric_counts_unique_document_ranks(metric):
    assert metric(["a", "a", "b"], {"a", "b"}, k=2) == 1.0


@pytest.mark.parametrize("metric", [recall_at_k, reciprocal_rank_at_k, ndcg_at_k])
def test_metric_scores_empty_rankings_as_zero(metric):
    assert metric([], {"a"}, k=10) == 0.0


@pytest.mark.parametrize("metric", [recall_at_k, reciprocal_rank_at_k, ndcg_at_k])
def test_metric_rejects_queries_without_positive_labels(metric):
    with pytest.raises(ValueError, match="known relevant document"):
        metric(["a"], set(), k=10)


@pytest.mark.parametrize("metric", [recall_at_k, reciprocal_rank_at_k, ndcg_at_k])
def test_metric_rejects_nonpositive_cutoff(metric):
    with pytest.raises(ValueError, match="positive"):
        metric(["a"], {"a"}, k=0)
