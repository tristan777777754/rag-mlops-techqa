import argparse
import json
from pathlib import Path
from time import perf_counter

from run_baseline import CHUNKS, QUERIES, SPLIT_MANIFEST, sha256, top_unique_documents

TOP_K = 5
WARMUP_COUNT = 3
WARMUP_QUESTION = "How do I troubleshoot a failed backup?"


def measure_latency(index_path: Path, questions: list[str]) -> tuple[float, float]:
    import numpy as np

    from techqa_rag.retrieval.dense import DenseIndex

    index = DenseIndex(index_path)
    for _ in range(WARMUP_COUNT):
        top_unique_documents(index.search(WARMUP_QUESTION), TOP_K)

    times_ms = []
    for question in questions:
        start = perf_counter()
        hits = top_unique_documents(index.search(question), TOP_K)
        times_ms.append((perf_counter() - start) * 1000)
        if len(hits) != TOP_K:
            raise ValueError(f"Expected {TOP_K} distinct documents, got {len(hits)}")

    p50, p95 = np.percentile(times_ms, [50, 95])
    return float(p50), float(p95)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Dense Top-5 validation latency.")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--candidate-80", type=Path, required=True)
    parser.add_argument("--candidate-284", type=Path, required=True)
    args = parser.parse_args()

    import pyarrow.parquet as pq

    split = json.loads(SPLIT_MANIFEST.read_text(encoding="utf-8"))
    validation_ids = {
        row["query_id"] for row in split["assignments"] if row["split"] == "val"
    }
    queries = pq.read_table(
        QUERIES,
        columns=["query_id", "question"],
        filters=[("split", "=", "val")],
    ).sort_by("query_id")
    if not validation_ids or set(queries["query_id"].to_pylist()) != validation_ids or (
        len(queries) != len(validation_ids)
    ):
        raise ValueError("Validation query IDs do not match the frozen split")
    questions = queries["question"].to_pylist()

    indexes = {
        "Base MiniLM": args.base,
        "Fine-tuned (80 pairs)": args.candidate_80,
        "Fine-tuned (284 pairs)": args.candidate_284,
    }
    chunks_hash = sha256(CHUNKS)
    index_versions = {}
    for label, index_path in indexes.items():
        manifest_path = index_path.with_suffix(".manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            manifest["requested_limit"] is not None
            or manifest["indexed_chunk_count"] != manifest["corpus_chunk_count"]
            or manifest["chunks_sha256"] != chunks_hash
        ):
            raise ValueError(f"{index_path} does not cover the current full corpus")
        if manifest["embeddings_sha256"] != sha256(index_path):
            raise ValueError(f"Embedding checksum mismatch for {index_path}")
        index_versions[label] = manifest["index_version"]

    print("Dense validation Top-5 latency (CPU)", flush=True)
    for label, index_path in indexes.items():
        p50, p95 = measure_latency(index_path, questions)
        print(
            f"{label} | queries={len(questions)} | p50={p50:.2f} ms"
            f" | p95={p95:.2f} ms | index_version={index_versions[label]}",
            flush=True,
        )


if __name__ == "__main__":
    main()
