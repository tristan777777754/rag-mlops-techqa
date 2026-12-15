import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from scripts import build_release_bundle, promote_release, rollback_release
from techqa_rag.release.bundle import build_manifest, sha256
from techqa_rag.retrieval.bm25 import SearchHit
from techqa_rag.serving.api import app


def run_cli(module, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", [module.__name__, *map(str, args)])
    module.main()


def stage(root, release_id, monkeypatch, gate="PASS"):
    path = root / release_id
    path.mkdir()
    artifacts = {
        "embeddings": path / "embeddings.parquet",
        "chunks": path / "chunks.parquet",
        "raw_snapshot": path / "raw.json",
        "split_manifest": path / "split.json",
    }
    pq.write_table(
        pa.table(
            {
                "chunk_id": [release_id],
                "doc_id": [release_id],
                "embedding": pa.array([[1, 0]], type=pa.list_(pa.float32(), 2)),
            }
        ),
        artifacts["embeddings"],
    )
    pq.write_table(
        pa.table(
            {
                "chunk_id": [release_id],
                "doc_id": [release_id],
                "text": [f"Answer from {release_id}"],
                "chunker_version": ["v1"],
            }
        ),
        artifacts["chunks"],
    )
    documents = path / "documents.parquet"
    pq.write_table(
        pa.table({"doc_id": [release_id], "source_filename": ["source.txt"]}), documents
    )
    artifacts["raw_snapshot"].write_text(
        json.dumps({"dataset_id": "test/data", "revision": "a" * 40}), encoding="utf-8"
    )
    artifacts["split_manifest"].write_text('{"seed":42}', encoding="utf-8")
    index_hash = sha256(artifacts["embeddings"])
    index_path = artifacts["embeddings"].with_suffix(".manifest.json")
    index = {
        "schema_version": 1,
        "model_id": "test/model",
        "model_revision": "b" * 40,
        "embedding_dim": 2,
        "max_seq_length": 256,
        "normalized_embeddings": True,
        "index_version": index_hash,
        "embeddings_sha256": index_hash,
        "chunks_sha256": sha256(artifacts["chunks"]),
        "chunker_version": "v1",
        "indexed_chunk_count": 1,
        "corpus_chunk_count": 1,
    }
    index_path.write_text(json.dumps(index), encoding="utf-8")
    bundle = path / "index_bundle.json"
    bundle.write_text(json.dumps(build_manifest(**artifacts)), encoding="utf-8")
    manifest = path / "release.json"
    artifact_args = [
        item
        for key, value in artifacts.items()
        for item in (f"--{key.replace('_', '-')}", value)
    ]
    run_cli(
        build_release_bundle,
        monkeypatch,
        "--release-id",
        release_id,
        "--index-bundle",
        bundle,
        "--documents",
        documents,
        "--output",
        manifest,
        *artifact_args,
    )
    report = path / "quality.json"
    report.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "release_id": release_id,
                "evaluation_split": "val",
                "model_index_check": "PASS",
                "quality_gate": gate,
                "model_revision": index["model_revision"],
                "index_type": "local_parquet",
                "index_version": index_hash,
                "chunker_version": "v1",
                "corpus_sha256": index["chunks_sha256"],
            }
        ),
        encoding="utf-8",
    )
    approval = path / "approval.json"
    approval.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "decision": "approved",
                "approved_by": "Synthetic reviewer",
                "release_manifest_sha256": sha256(manifest),
                "quality_report_sha256": sha256(report),
            }
        ),
        encoding="utf-8",
    )
    return manifest, report, approval, index_path


def promote(pointer, release, monkeypatch):
    manifest, report, approval, _ = release
    run_cli(
        promote_release,
        monkeypatch,
        "--activate-pointer",
        pointer,
        "--manifest",
        manifest,
        "--expected-sha256",
        sha256(manifest),
        "--quality-report",
        report,
        "--approval",
        approval,
    )


def test_local_release_lifecycle(tmp_path, monkeypatch, capsys, caplog):
    class FixtureDenseIndex:
        def __init__(self, embeddings: Path, *, local_files_only: bool):
            assert local_files_only
            self.model = SimpleNamespace(get_embedding_dimension=lambda: 2)
            self.row = pq.read_table(embeddings).to_pylist()[0]

        def search(self, question):
            yield SearchHit(self.row["chunk_id"], self.row["doc_id"], 1.0)

    monkeypatch.setitem(
        sys.modules,
        "techqa_rag.retrieval.dense",
        SimpleNamespace(DenseIndex=FixtureDenseIndex),
    )
    pointer = tmp_path / "active.json"
    monkeypatch.setenv("TECHQA_ACTIVE_POINTER", str(pointer))
    first = stage(tmp_path, "first", monkeypatch)
    second = stage(tmp_path, "second", monkeypatch)
    failed = stage(tmp_path, "failed", monkeypatch, gate="FAIL")
    promote(pointer, first, monkeypatch)

    def query():
        with TestClient(app) as client:
            assert client.get("/health/ready").status_code == 200
            response = client.post("/v1/search", json={"question": "Example question"})
            assert response.status_code == 200
            result = response.json()
            del result["query_id"]
            return result

    original = query()
    assert original["release_id"] == "first"
    assert original["results"][0]["doc_id"] == "first"
    pointer_before = pointer.read_bytes()
    with pytest.raises(SystemExit) as rejected:
        promote(pointer, failed, monkeypatch)
    assert rejected.value.code == 2
    assert "Quality gate did not pass" in capsys.readouterr().err
    assert pointer.read_bytes() == pointer_before
    promote(pointer, second, monkeypatch)
    activated = query()
    assert activated["release_id"] == "second"
    assert activated["index_version"] != original["index_version"]
    assert activated["results"][0]["doc_id"] == "second"

    index_path = second[3]
    broken = json.loads(index_path.read_bytes())
    broken["embedding_dim"] = 3
    index_path.write_text(json.dumps(broken), encoding="utf-8")
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert (
            client.post("/v1/search", json={"question": "Example question"}).status_code
            == 503
        )
    assert "Embedding dimension differs from index manifest" in caplog.text

    first_documents = first[0].parent / "documents.parquet"
    original_documents = first_documents.read_bytes()
    first_documents.write_bytes(original_documents + b"changed")
    before_rollback = pointer.read_bytes()
    with pytest.raises(SystemExit) as corrupt:
        run_cli(
            rollback_release,
            monkeypatch,
            "--active-pointer",
            pointer,
            "--release-id",
            "first",
        )
    assert corrupt.value.code == 2
    assert "Documents checksum differs" in capsys.readouterr().err
    assert pointer.read_bytes() == before_rollback
    first_documents.write_bytes(original_documents)
    run_cli(
        rollback_release,
        monkeypatch,
        "--active-pointer",
        pointer,
        "--release-id",
        "first",
    )
    assert "Restored release first in " in capsys.readouterr().out
    assert query() == original
