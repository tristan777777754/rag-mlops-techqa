import json
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from scripts.feedback import display, review
from techqa_rag.feedback import BUNDLE, CHUNKS, SPLIT, Store, load_pool, train_pool
from techqa_rag.release.bundle import sha256
from techqa_rag.serving import api


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf8")
    return sha256(path)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TECHQA_ACTIVE_POINTER", raising=False)
    monkeypatch.setenv("TECHQA_EMBEDDINGS", "mock")
    monkeypatch.setenv("TECHQA_FEEDBACK_DB", str(tmp_path / "db.sqlite3"))
    monkeypatch.setenv("TECHQA_FEEDBACK_TOKEN", "a" * 32)
    records = [
        {"id": key, "question": "private " + key, "is_impossible": key == "impossible"}
        for key in ("train", "val", "test", "impossible")
    ]
    assignments = [
        {
            "query_id": r["id"],
            "group_id": r["id"],
            "split": "train" if r["is_impossible"] else r["id"],
        }
        for r in records
    ]
    raw = write(Path("data/raw/TechQA-RAG-Eval/demo/train.json"), records)
    split = write(
        SPLIT,
        {
            "dataset_revision": "demo",
            "source_questions_sha256": raw,
            "assignments": assignments,
        },
    )
    CHUNKS.parent.mkdir(parents=True)
    pq.write_table(
        pa.table({"chunk_id": ["c"], "text": ["private passage"], "doc_id": ["d"]}),
        CHUNKS,
    )
    pq.write_table(
        pa.table({"doc_id": ["d"], "source_filename": ["private.txt"]}),
        CHUNKS.with_name("documents.parquet"),
    )
    write(BUNDLE, {"chunks_sha256": sha256(CHUNKS), "split_manifest_sha256": split})
    hit = SimpleNamespace(chunk_id="c", doc_id="d", score=0.7)
    monkeypatch.setattr(
        api,
        "load_bundle",
        lambda *a, **kw: SimpleNamespace(search=lambda q: iter([hit])),
    )
    return tmp_path / "db.sqlite3"


def test_consent_auth_and_provenance(setup, monkeypatch):
    with TestClient(api.app) as c:
        store = api.app.state.feedback
        payload = {"question": "private train"}
        ordinary = c.post("/v1/search", json=payload).json()
        assert "trace_id" not in ordinary
        payload["feedback_consent"] = True
        assert c.post("/v1/search", json=payload).status_code == 401
        body = {
            "query_id": ordinary["query_id"],
            "rating": 5,
            "chosen_relevant_chunk_ids": ["c"],
        }
        assert c.post("/v1/feedback", json=body).status_code == 401
        c.headers.update({"Authorization": "Bearer " + "a" * 32})
        assert c.post("/v1/feedback", json=body).status_code == 404
        for key in ("test", "val", "impossible", "unknown"):
            assert (
                c.post(
                    "/v1/search", json=dict(payload, question="private " + key)
                ).status_code
                == 422
            )
        with store.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM searches").fetchone()[0] == 0
        result = c.post("/v1/search", json=payload).json()
        body["query_id"] = result["query_id"]
        for changes in (
            {"rating": 6},
            {"rating": True},
            {"reviewer": "self"},
            {"chosen_relevant_chunk_ids": ["x"]},
            {"chosen_relevant_chunk_ids": ["c", "c"]},
        ):
            assert c.post("/v1/feedback", json=body | changes).status_code == 422
        response = c.post("/v1/feedback", json=body)
        assert response.status_code == 201
        assert response.json()["review_status"] == "pending"
        assert c.post("/v1/feedback", json=body).status_code == 409
        assert store.rows()[0]["trace_id"] == result["trace_id"]
        assert store.rows()[0]["release_id"] == result["release_id"]
        assert b"private" not in setup.read_bytes()
        assert b"a" * 32 not in setup.read_bytes()
    monkeypatch.delenv("TECHQA_FEEDBACK_DB")
    with TestClient(api.app) as c:
        assert c.post("/v1/feedback", json=body).status_code == 404


def test_review_export(setup, monkeypatch):
    store = Store(setup, sha256(BUNDLE), load_pool())
    for key in ("one", "two", "three", "four"):
        store.record(key, "private train", ["c"])
    fid = store.submit("one", 4, ["c"])
    rejected = store.submit("two", 2, ["c"])
    empty = store.submit("three", 1, [])
    with pytest.raises(ValueError):
        store.review(empty, "r1", "approved")
    store.review(rejected, "r1", "rejected")
    with pytest.raises(ValueError):
        store.export()
    monkeypatch.setattr("builtins.input", lambda prompt: "approved")
    review(store, "r1")
    with pytest.raises(ValueError):
        store.review(fid, "r2", "rejected")
    path = store.export()
    assert store.export() == path and sha256(path) in path.name
    data = json.loads(path.read_bytes())
    assert len(data["qrels"]) == 1
    row = data["qrels"][0]
    assert (row["query_id"], row["chunk_id"]) == ("train", "c")
    assert [e["feedback_id"] for e in row["evidence"]] == [fid]
    assert b"private" not in path.read_bytes()
    other = store.submit("four", 5, ["c"])
    store.review(other, "r2", "approved")
    combined = json.loads(store.export().read_bytes())
    assert len(combined["qrels"]) == 1 and len(combined["qrels"][0]["evidence"]) == 2
    assert path.exists()
    SPLIT.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Split fingerprint"):
        store.export()


def test_group_and_redaction():
    with pytest.raises(ValueError):
        train_pool(
            [],
            [
                {"query_id": s, "group_id": "shared", "split": s}
                for s in ("train", "test")
            ],
        )
    assert display("a@b.com token=secret 127.0.0.1") == "[masked] [masked] [masked]"


def test_other_release_cannot_vote(setup):
    store = Store(setup, sha256(BUNDLE), load_pool())
    store.record("one", "private train", ["c"])
    with pytest.raises(LookupError):
        Store(setup, "another", load_pool()).submit("one", 5, ["c"])
