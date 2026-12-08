import argparse
import json
from itertools import chain
from pathlib import Path
from statistics import mean
from time import perf_counter

from run_baseline import (
    CHUNKS,
    CUTOFFS,
    QRELS,
    QUERIES,
    SPLIT_MANIFEST,
    score_ranking,
    sha256,
    top_unique_documents,
)

TOP_K = 5
WARMUP_COUNT = 3
WARMUP_QUESTION = "How do I troubleshoot a failed backup?"


def evaluate_index(index_path, queries, relevant_by_query):
    import numpy as np

    from techqa_rag.retrieval.dense import DenseIndex

    index = DenseIndex(index_path)
    for _ in range(WARMUP_COUNT):
        top_unique_documents(index.search(WARMUP_QUESTION), TOP_K)

    times_ms = []
    scores_by_impossible = {True: [], False: []}
    quality = []
    for row in queries:
        start = perf_counter()
        search_hits = index.search(row["question"])
        hits = top_unique_documents(search_hits, TOP_K)
        times_ms.append((perf_counter() - start) * 1000)
        if len(hits) != TOP_K:
            raise ValueError(f"Expected {TOP_K} distinct documents, got {len(hits)}")
        impossible = row["is_impossible"]
        scores_by_impossible[impossible].append(next(iter(hits.values())).score)
        relevant = relevant_by_query.get(row["query_id"])
        if not impossible and relevant:
            ranked = top_unique_documents(
                chain(hits.values(), search_hits), max(CUTOFFS)
            )
            quality.append(score_ranking(list(ranked), relevant))

    if not quality or not all(scores_by_impossible.values()):
        raise ValueError(
            "Validation requires scored queries and both is_impossible groups"
        )
    metrics = {name: mean(row[name] for row in quality) for name in quality[0]}
    latency = np.percentile(times_ms, [50, 95])
    return metrics, latency, scores_by_impossible, len(quality)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare Dense candidates on validation."
    )
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--candidate-80", type=Path, required=True)
    parser.add_argument("--candidate-284", type=Path, required=True)
    args = parser.parse_args()

    import numpy as np
    import pyarrow.parquet as pq

    split = json.loads(SPLIT_MANIFEST.read_text(encoding="utf-8"))
    validation_ids = {
        row["query_id"] for row in split["assignments"] if row["split"] == "val"
    }
    queries = pq.read_table(
        QUERIES,
        columns=["query_id", "question", "is_impossible"],
        filters=[("split", "=", "val")],
    ).sort_by("query_id")
    if (
        not validation_ids
        or set(queries["query_id"].to_pylist()) != validation_ids
        or (len(queries) != len(validation_ids))
    ):
        raise ValueError("Validation query IDs do not match the frozen split")
    validation_queries = queries.to_pylist()
    qrels = pq.read_table(
        QRELS,
        columns=["query_id", "doc_id"],
        filters=[("query_id", "in", sorted(validation_ids)), ("relevance", ">", 0)],
    )
    relevant_by_query: dict[str, set[str]] = {}
    for row in qrels.to_pylist():
        relevant_by_query.setdefault(row["query_id"], set()).add(row["doc_id"])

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

    print(
        "Dense validation quality, Top-5 latency (CPU), and Top-1 score distributions",
        flush=True,
    )
    for path in (CHUNKS, QUERIES, QRELS, SPLIT_MANIFEST):
        print(f"{path.name} SHA-256: {chunks_hash if path == CHUNKS else sha256(path)}")
    base_metrics = None
    for label, index_path in indexes.items():
        metrics, (p50, p95), groups, scored = evaluate_index(
            index_path, validation_queries, relevant_by_query
        )
        if base_metrics is None:
            base_metrics = metrics
        print(
            f"\n{label} | queries={len(validation_queries)} | p50={p50:.2f} ms"
            f" | p95={p95:.2f} ms | index_version={index_versions[label]}",
            flush=True,
        )
        print(
            f"Quality (n={scored}, other without positive qrels={len(groups[False]) - scored})"
        )
        for name, value in metrics.items():
            print(f"  {name}: {value:.4f} ({value - base_metrics[name]:+.4f} vs base)")
        for impossible, scores in groups.items():
            p10, median, p90 = np.percentile(scores, [10, 50, 90])
            group = "is_impossible" if impossible else "other validation queries"
            print(
                f"  {group} (n={len(scores)}): p10={p10:.4f} p50={median:.4f} p90={p90:.4f}"
            )
        print(flush=True)


if __name__ == "__main__":
    main()
