"""Build and load a versioned local Parquet retrieval bundle."""

import hashlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pyarrow.parquet as pq

if TYPE_CHECKING:
    from techqa_rag.retrieval.dense import DenseIndex


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_manifest(
    embeddings: Path, chunks: Path, raw_snapshot: Path, split_manifest: Path
) -> dict:
    index_path = embeddings.with_suffix(".manifest.json")
    index_bytes = index_path.read_bytes()
    index = json.loads(index_bytes)
    model_revision = index.get("model_revision")
    if (
        index.get("schema_version") != 1
        or index.get("local_checkpoint")
        or not index.get("model_id")
        or not re.fullmatch(r"[0-9a-f]{40}", model_revision or "")
        or index.get("normalized_embeddings") is not True
    ):
        raise ValueError("Expected a v1 index with a pinned pretrained model")

    index_hash = sha256(embeddings)
    if index_hash != index["embeddings_sha256"] or index_hash != index["index_version"]:
        raise ValueError("Embedding file SHA-256 differs from index manifest")
    if (chunks_hash := sha256(chunks)) != index["chunks_sha256"]:
        raise ValueError("Chunk file SHA-256 differs from index manifest")

    corpus = pq.ParquetFile(chunks)
    chunkers = corpus.read(columns=["chunker_version"]).column(0).unique().to_pylist()
    if chunkers != [index["chunker_version"]] or not index["chunker_version"]:
        raise ValueError("Corpus chunker version differs from index manifest")

    vectors = pq.ParquetFile(embeddings)
    vector_type = vectors.schema_arrow.field("embedding").type
    if getattr(vector_type, "list_size", None) != index["embedding_dim"]:
        raise ValueError("Embedding dimension differs from index manifest")
    count = vectors.metadata.num_rows
    if (
        not count
        or count != corpus.metadata.num_rows
        or count != index["indexed_chunk_count"]
        or count != index["corpus_chunk_count"]
    ):
        raise ValueError("Bundle requires a full, nonempty corpus index")

    snapshot_bytes = raw_snapshot.read_bytes()
    source = json.loads(snapshot_bytes)
    if not source.get("dataset_id") or not re.fullmatch(
        r"[0-9a-f]{40}", source.get("revision", "")
    ):
        raise ValueError("Raw snapshot must identify a pinned dataset revision")
    split_bytes = split_manifest.read_bytes()
    split = json.loads(split_bytes)
    return {
        "schema_version": 1,
        "index_type": "local_parquet",
        "model_id": index["model_id"],
        "model_revision": model_revision,
        "embedding_dim": index["embedding_dim"],
        "normalized_embeddings": True,
        "max_seq_length": index["max_seq_length"],
        "indexed_chunk_count": count,
        "index_version": index_hash,
        "index_manifest_sha256": hashlib.sha256(index_bytes).hexdigest(),
        "chunker_version": index["chunker_version"],
        "chunks_sha256": chunks_hash,
        "dataset_id": source["dataset_id"],
        "dataset_revision": source["revision"],
        "raw_snapshot_sha256": hashlib.sha256(snapshot_bytes).hexdigest(),
        "split_manifest_sha256": hashlib.sha256(split_bytes).hexdigest(),
        "split_seed": split["seed"],
    }


def verify_bundle(
    expected: dict,
    *,
    embeddings: Path,
    chunks: Path,
    raw_snapshot: Path,
    split_manifest: Path,
) -> dict:
    if expected.get("schema_version") != 1:
        raise ValueError("Unsupported bundle schema version")
    actual = build_manifest(embeddings, chunks, raw_snapshot, split_manifest)
    if expected != actual:
        fields = sorted(
            k
            for k in expected.keys() | actual.keys()
            if expected.get(k) != actual.get(k)
        )
        raise ValueError(f"Bundle manifest differs from artifacts: {', '.join(fields)}")
    return actual


def load_bundle(
    manifest_path: Path | dict,
    *,
    embeddings: Path,
    chunks: Path,
    raw_snapshot: Path,
    split_manifest: Path,
    local_files_only: bool = False,
) -> DenseIndex:
    expected = (
        json.loads(manifest_path.read_bytes())
        if isinstance(manifest_path, Path)
        else manifest_path
    )
    actual = verify_bundle(
        expected,
        embeddings=embeddings,
        chunks=chunks,
        raw_snapshot=raw_snapshot,
        split_manifest=split_manifest,
    )

    from techqa_rag.retrieval.dense import DenseIndex

    loaded = DenseIndex(embeddings, local_files_only=local_files_only)
    if loaded.model.get_embedding_dimension() != actual["embedding_dim"]:
        raise ValueError("Loaded model embedding dimension differs from bundle")
    return loaded
