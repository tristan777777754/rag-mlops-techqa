import json
from collections.abc import Iterator
from hashlib import file_digest
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from sentence_transformers import SentenceTransformer

from techqa_rag.retrieval.bm25 import SearchHit


class DenseIndex:
    def __init__(
        self, embeddings_path: Path, *, local_files_only: bool = False
    ) -> None:
        manifest_path = embeddings_path.with_suffix(".manifest.json")
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.dimension = self.manifest["embedding_dim"]

        if not self.manifest["normalized_embeddings"]:
            raise ValueError("Dense search requires normalized embeddings")

        table = pq.read_table(
            embeddings_path, columns=["chunk_id", "doc_id", "embedding"]
        )
        embeddings = table["embedding"].combine_chunks()
        if embeddings.type.list_size != self.dimension:
            raise ValueError("Embedding dimension differs from manifest")
        if table.num_rows != self.manifest["indexed_chunk_count"]:
            raise ValueError("Embedding row count differs from manifest")

        self.vectors = embeddings.values.to_numpy().reshape(
            table.num_rows, self.dimension
        )
        self.chunk_ids = table["chunk_id"].to_pylist()
        self.doc_ids = table["doc_id"].to_pylist()

        model_id = self.manifest["model_id"]
        revision = self.manifest["model_revision"]
        if self.manifest.get("local_checkpoint"):
            with (Path(model_id) / "model.safetensors").open("rb") as weights:
                if file_digest(weights, "sha256").hexdigest() != revision:
                    raise ValueError("Checkpoint weights differ from index manifest")
            revision = None
        self.model = SentenceTransformer(
            model_id, revision=revision, device="cpu", local_files_only=local_files_only
        )
        if self.model.max_seq_length != self.manifest["max_seq_length"]:
            raise ValueError("Model max sequence length differs from manifest")

    def search(self, query: str) -> Iterator[SearchHit]:
        query_vector = self.model.encode([query], normalize_embeddings=True)[0]
        if query_vector.shape != (self.dimension,):
            raise ValueError("Query embedding dimension differs from index")

        scores = self.vectors @ query_vector
        if not np.isfinite(scores).all():
            raise ValueError("Dense search produced non-finite scores")

        for position in np.argsort(-scores, kind="stable"):
            yield SearchHit(
                chunk_id=self.chunk_ids[position],
                doc_id=self.doc_ids[position],
                score=float(scores[position]),
            )
