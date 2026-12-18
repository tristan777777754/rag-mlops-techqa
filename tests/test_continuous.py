import json

import pytest

from scripts import train_candidate as ct
from scripts.ct_tracking import eligible
from techqa_rag.continuous import merge_pairs
from techqa_rag.release.bundle import sha256


def test_v3_rejects_tampered_snapshot(tmp_path, monkeypatch):
    from scripts import build_feedback_v3

    monkeypatch.setattr(build_feedback_v3, "OUTPUT", tmp_path)
    src = tmp_path / "feedback_dataset_v3"
    src.mkdir()
    (src / "metadata.json").write_text("{}")
    with pytest.raises(ValueError, match="V3 fingerprint mismatch"):
        ct.copy_v3(tmp_path / "copy", {})


@pytest.mark.parametrize(
    "flags", [["--v3"], ["--cuda"], ["--full", "--v3", "--feedback", "v2.json"]]
)
def test_invalid_phase_b_options(flags, monkeypatch):
    monkeypatch.setattr("sys.argv", ["train_candidate", *flags])
    with pytest.raises(SystemExit) as exc:
        ct.main()
    assert exc.value.code == 2


def merge(doc="a", decision="approved", qid="q", count=1, chunk="new"):
    base = [
        {
            "query_id": "q",
            "query": "text",
            "positive_doc_id": "a",
            "positive_chunk_id": "old",
        }
    ]
    labels = [
        {
            "query_id": qid,
            "chunk_id": chunk,
            "relevance": 1,
            "evidence": [
                {"review_status": decision, "reviewed_at": "now", "reviewer": "human"}
            ],
        }
    ] * count
    chunks = {chunk: {"doc_id": doc, "embedding_text": "passage"}}
    return merge_pairs(
        base,
        labels,
        {"q": "text", "other": "more", "heldout": "no"},
        chunks,
        {"q", "other"},
    )


@pytest.mark.parametrize(
    "options,action,size",
    [
        ({}, "replace", 1),
        ({"chunk": "old"}, "duplicate", 1),
        ({"qid": "other"}, "add", 2),
    ],
)
def test_overlay(options, action, size):
    pairs, changes = merge(**options)
    assert len(pairs) == size and changes[0]["action"] == action
    assert changes[0]["reviewed_chunk"] in {r["positive_chunk_id"] for r in pairs}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"qid": "heldout"},
        {"decision": "pending"},
        {"decision": "rejected"},
        {"doc": "other"},
        {"count": 2},
    ],
)
def test_refuse_unsafe_overlay(kwargs):
    with pytest.raises(ValueError):
        merge(**kwargs)


def test_reject_changed_artifact(tmp_path, monkeypatch):
    base = tmp_path / "pairs"
    base.write_bytes(b"v1")
    feedback = tmp_path / "candidates-fake.json"
    feedback.write_bytes(b"tampered")
    monkeypatch.setattr("techqa_rag.continuous.BUNDLE", base)
    with pytest.raises(ValueError, match="fingerprint"):
        ct.prepare(
            tmp_path,
            base,
            feedback,
            base,
            {"base_release": sha256(base), "base_pairs_sha256": sha256(base)},
        )


def test_registration_conditions():
    bundle = {
        "indexed_chunk_count": 2,
        "chunks_sha256": "a",
        "chunker_version": "1",
        "embedding_dim": 2,
        "max_seq_length": 3,
        "normalized_embeddings": True,
    }
    info = {"mode": "full", "bundle": bundle}
    index = dict(
        **bundle,
        corpus_chunk_count=2,
        requested_limit=None,
        local_checkpoint=True,
        model_revision="w",
        embeddings_sha256="i",
        index_version="i",
    )
    report = {"status": "PASS", "split": "val", "counts": {"scored": 1}}
    ct.check_index(index, bundle, "w", "i", True)
    assert eligible(info, report, index)
    for change in ({"split": "test"}, {"status": "FAIL"}, {"status": "BLOCKED"}):
        assert not eligible(info, report | change, index)
    assert not eligible(dict(info, mode="smoke"), report, index)
    for change in (
        {"requested_limit": 1},
        {"indexed_chunk_count": 1},
        {"model_revision": "wrong"},
        {"embeddings_sha256": "other"},
    ):
        with pytest.raises(ValueError):
            ct.check_index(index | change, bundle, "w", "i", True)


@pytest.mark.parametrize("value,status", [(0.5, "PASS"), (0.3, "FAIL")])
def test_real_gate_with_synthetic_validation(tmp_path, monkeypatch, value, status):
    monkeypatch.setenv("PYTHONPATH", "src")
    weights = tmp_path / "model/checkpoint/model.safetensors"
    weights.parent.mkdir(parents=True)
    weights.write_bytes(b"synthetic")
    index = {"model_revision": sha256(weights)}
    ct.write(tmp_path / "embeddings.manifest.json", index)
    report = {
        "split": "val",
        "counts": {"scored": 1},
        "evaluation_policy": {"fixture": True},
        "rankings": [{"query_id": "val1", "known_relevant_doc_ids": ["d"]}],
        "run_manifest": {
            "dense": {"index_manifest": index},
            "sha256": {name: "synthetic" for name in ct.EVALUATION_INPUTS},
        },
        "metrics": {"Recall@5": 0.5, "MRR@10": 0.5, "nDCG@10": 0.5},
    }
    monkeypatch.setattr(ct, "BASE_REPORT", tmp_path / "baseline.json")
    ct.write(ct.BASE_REPORT, report)
    report["metrics"]["Recall@5"] = value

    def fake_validation(*cmd, **kwargs):
        assert cmd[cmd.index("--split") + 1] == "val"
        ct.write(tmp_path / "validation.json", report)

    monkeypatch.setattr(ct, "run", fake_validation)
    assert ct.gate(tmp_path, True)["status"] == status
    report["rankings"][0]["query_id"] = "different"
    with pytest.raises(ValueError, match="supervision"):
        ct.gate(tmp_path, True)
    assert json.loads(ct.BASE_REPORT.read_bytes())["metrics"]["Recall@5"] == 0.5
