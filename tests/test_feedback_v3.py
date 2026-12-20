import pytest

from scripts.build_feedback_v3 import audit_groups, group_queries
from techqa_rag.continuous import merge_pairs


@pytest.mark.parametrize(
    "name,text", [("held", "different"), ("other", "held\r\ntext")]
)
def test_document_bridge(name, text):
    rows = [
        {"id": "a", "question": "first", "contexts": []},
        {
            "id": "b",
            "question": "second",
            "contexts": [{"filename": "held", "text": "held\ntext"}],
        },
    ]
    expected = group_queries(rows, [])
    audit_groups(rows, [], expected, {"a": [{"filename": "new", "text": "ok"}]})
    with pytest.raises(ValueError, match="links frozen"):
        audit_groups(rows, [], expected, {"a": [{"filename": name, "text": text}]})


def test_exact_move_only():
    args = (
        [
            {
                "query_id": "a",
                "query": "question",
                "positive_doc_id": "old",
                "positive_chunk_id": "one",
            }
        ],
        [
            {
                "query_id": "a",
                "chunk_id": "two",
                "relevance": 1,
                "evidence": [
                    {
                        "review_status": "approved",
                        "reviewer": "human",
                        "reviewed_at": "now",
                    }
                ],
            }
        ],
        {"a": "question"},
        {"two": {"doc_id": "new", "embedding_text": "new text"}},
        {"a"},
    )
    with pytest.raises(ValueError, match="conflict"):
        merge_pairs(*args, audited_moves=frozenset({("a", "one", "other")}))
    pairs, _ = merge_pairs(*args, audited_moves=frozenset({("a", "one", "two")}))
    assert pairs[0]["positive_doc_id"] == "new"
