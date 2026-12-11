import json
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from techqa_rag.release.bundle import build_manifest, load_bundle, sha256


@pytest.fixture
def bundle(tmp_path):
    artifacts = {
        "embeddings": tmp_path / "embeddings.parquet",
        "chunks": tmp_path / "chunks.parquet",
        "raw_snapshot": tmp_path / "raw_snapshot.json",
        "split_manifest": tmp_path / "split_manifest.json",
    }
    pq.write_table(
        pa.table(
            {
                "chunk_id": ["a", "b"],
                "doc_id": ["doc-a", "doc-b"],
                "embedding": pa.array([[1, 0], [0, 1]], type=pa.list_(pa.float32(), 2)),
            }
        ),
        artifacts["embeddings"],
    )
    pq.write_table(pa.table({"chunker_version": ["v1", "v1"]}), artifacts["chunks"])
    artifacts["raw_snapshot"].write_text(
        json.dumps({"dataset_id": "test/data", "revision": "a" * 40}), encoding="utf-8"
    )
    artifacts["split_manifest"].write_text('{"seed":42}', encoding="utf-8")
    index_hash = sha256(artifacts["embeddings"])
    index_manifest = artifacts["embeddings"].with_suffix(".manifest.json")
    index_manifest.write_text(
        json.dumps(
            {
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
                "indexed_chunk_count": 2,
                "corpus_chunk_count": 2,
            }
        ),
        encoding="utf-8",
    )
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(build_manifest(**artifacts)), encoding="utf-8")
    return path, artifacts


@pytest.mark.parametrize(
    "field,value", [("model_revision", "c" * 40), ("embedding_dim", 3)]
)
def test_index_manifest_mismatch(bundle, field, value):
    path, artifacts = bundle
    index_path = artifacts["embeddings"].with_suffix(".manifest.json")
    index = json.loads(index_path.read_bytes())
    index[field] = value
    index_path.write_text(json.dumps(index), encoding="utf-8")
    with pytest.raises(ValueError, match="model_revision|dimension"):
        load_bundle(path, **artifacts)


@pytest.mark.parametrize("artifact", ["embeddings", "chunks", "split_manifest"])
def test_changed_artifact_is_rejected(bundle, artifact):
    path, artifacts = bundle
    with artifacts[artifact].open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(ValueError, match="SHA-256|split_manifest_sha256"):
        load_bundle(path, **artifacts)


def test_missing_index_is_rejected(bundle):
    path, artifacts = bundle
    artifacts["embeddings"].unlink()
    with pytest.raises(FileNotFoundError, match="embeddings.parquet"):
        load_bundle(path, **artifacts)


def test_bundle_loads_and_searches_on_cpu(bundle, monkeypatch):
    pytest.importorskip("sentence_transformers")
    import numpy as np

    from techqa_rag.retrieval import dense

    path, artifacts = bundle
    model = SimpleNamespace(
        max_seq_length=256,
        get_embedding_dimension=lambda: 2,
        encode=lambda queries, normalize_embeddings: np.array([[0, 1]]),
    )

    def load_model(model_id, *, revision, device, local_files_only):
        assert (model_id, revision, device, local_files_only) == (
            "test/model",
            "b" * 40,
            "cpu",
            True,
        )
        return model

    monkeypatch.setattr(dense, "SentenceTransformer", load_model)
    hit = next(load_bundle(path, local_files_only=True, **artifacts).search("query"))
    assert (hit.chunk_id, hit.doc_id, hit.score) == ("b", "doc-b", 1.0)

    model.get_embedding_dimension = lambda: 3
    with pytest.raises(ValueError, match="Loaded model embedding dimension"):
        load_bundle(path, local_files_only=True, **artifacts)
