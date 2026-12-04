import argparse
import json
import subprocess
from hashlib import file_digest
from importlib.metadata import version
from pathlib import Path
from platform import python_version
from statistics import mean

import pandas as pd
import yaml

from techqa_rag.evaluation.retrieval_metrics import (
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank_at_k,
)
from techqa_rag.retrieval.bm25 import TOKEN_PATTERN, BM25Index

ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data/processed/chunks.parquet"
QUERIES = ROOT / "data/processed/queries.parquet"
QRELS = ROOT / "data/processed/qrels.parquet"
SPLIT_MANIFEST = ROOT / "data/manifests/split_manifest.json"
DATA_CONFIG = ROOT / "configs/data.yaml"
CUTOFFS = (1, 5, 10)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--retriever", choices=["bm25", "dense"], default="bm25")
    parser.add_argument("--embeddings", type=Path)
    parser.add_argument("--split", choices=["val"], default="val")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.retriever == "dense" and args.embeddings is None:
        parser.error("--retriever dense requires --embeddings")
    if args.output is None:
        args.output = ROOT / f"reports/baselines/{args.retriever}_{args.split}.json"

    split_manifest = json.loads(SPLIT_MANIFEST.read_text(encoding="utf-8"))
    queries = pd.read_parquet(
        QUERIES,
        columns=["query_id", "question", "split", "is_impossible"],
        filters=[("split", "==", args.split)],
    ).sort_values("query_id")

    frozen_ids = {
        row["query_id"]
        for row in split_manifest["assignments"]
        if row["split"] == args.split
    }
    if set(queries["query_id"]) != frozen_ids or len(queries) != len(frozen_ids):
        raise ValueError("Validation query IDs do not match the frozen split.")

    qrels = pd.read_parquet(
        QRELS,
        columns=["query_id", "doc_id", "relevance"],
        filters=[
            ("query_id", "in", queries["query_id"].tolist()),
            ("relevance", ">", 0),
        ],
    )
    relevant_by_query = qrels.groupby("query_id")["doc_id"].agg(set).to_dict()

    answerable = queries.loc[~queries["is_impossible"]]
    eligible = answerable.loc[answerable["query_id"].isin(relevant_by_query)]
    if eligible.empty:
        raise ValueError("No answerable validation queries with positive qrels.")

    if args.retriever == "dense":
        from techqa_rag.retrieval.dense import DenseIndex

        embeddings_path = args.embeddings
        manifest_path = embeddings_path.with_suffix(".manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["requested_limit"] is not None:
            raise ValueError("Validation requires the full dense index.")
        if manifest["indexed_chunk_count"] != manifest["corpus_chunk_count"]:
            raise ValueError("Dense index does not cover the full corpus.")
        if manifest["chunks_sha256"] != sha256(CHUNKS):
            raise ValueError("Dense index was built from different chunks.")
        if manifest["embeddings_sha256"] != sha256(embeddings_path):
            raise ValueError("Dense embeddings checksum mismatch.")

        index = DenseIndex(embeddings_path)
        chunker_version = manifest["chunker_version"]
        chunk_count = manifest["indexed_chunk_count"]
        retriever_metadata = {
            "index_manifest": manifest,
            "index_manifest_sha256": sha256(manifest_path),
            "device": "cpu",
            "python": python_version(),
            "packages": {
                name: version(name)
                for name in ("numpy", "sentence-transformers", "torch", "transformers")
            },
        }
        retriever_source = ROOT / "src/techqa_rag/retrieval/dense.py"
        score_field = "dense_score"
    else:
        chunks = pd.read_parquet(
            CHUNKS, columns=["chunk_id", "doc_id", "text", "chunker_version"]
        )
        (chunker_version,) = chunks["chunker_version"].unique()
        chunk_count = len(chunks)
        k1, b = 1.2, 0.75
        index = BM25Index(
            chunks[["chunk_id", "doc_id", "text"]].itertuples(index=False, name=None),
            k1=k1,
            b=b,
        )
        retriever_metadata = {"k1": k1, "b": b, "token_pattern": TOKEN_PATTERN.pattern}
        retriever_source = ROOT / "src/techqa_rag/retrieval/bm25.py"
        score_field = "bm25_score"

    rankings = []
    for row in eligible.itertuples(index=False):
        top_hits = {}
        for hit in index.search(row.question):
            top_hits.setdefault(hit.doc_id, hit)
            if len(top_hits) == max(CUTOFFS):
                break

        ranked_docs = list(top_hits)
        relevant = relevant_by_query[row.query_id]
        metrics = {
            f"Recall@{k}": recall_at_k(ranked_docs, relevant, k) for k in CUTOFFS
        }
        metrics["MRR@10"] = reciprocal_rank_at_k(ranked_docs, relevant, 10)
        metrics["nDCG@10"] = ndcg_at_k(ranked_docs, relevant, 10)
        rankings.append(
            {
                "query_id": row.query_id,
                "known_relevant_doc_ids": sorted(relevant),
                "top_documents": [
                    {
                        "doc_id": hit.doc_id,
                        "best_chunk_id": hit.chunk_id,
                        score_field: hit.score,
                    }
                    for hit in top_hits.values()
                ],
                "metrics": metrics,
            }
        )

    averages = {
        name: mean(row["metrics"][name] for row in rankings)
        for name in rankings[0]["metrics"]
    }
    counts = {
        "total": len(queries),
        "impossible": len(queries) - len(answerable),
        "answerable_without_positive_qrels": len(answerable) - len(eligible),
        "scored": len(eligible),
    }
    report = {
        "schema_version": 1,
        "retriever": args.retriever,
        "split": args.split,
        "counts": counts,
        "metrics": averages,
        "evaluation_policy": {
            "ranking_unit": "unique_document",
            "document_rank": "first occurrence in the ranked chunks",
            "labels": "DATA-003 known positive documents (relevance > 0)",
            "denominator": "answerable validation queries with positive qrels",
        },
        "run_manifest": {
            "dataset": yaml.safe_load(DATA_CONFIG.read_text(encoding="utf-8")),
            "split_seed": split_manifest["seed"],
            "git_commit": git("rev-parse", "HEAD"),
            "git_dirty": bool(git("status", "--porcelain")),
            "chunker_version": chunker_version,
            "chunk_count": chunk_count,
            args.retriever: retriever_metadata,
            "sha256": {
                str(path.relative_to(ROOT)): sha256(path)
                for path in (
                    CHUNKS,
                    QUERIES,
                    QRELS,
                    SPLIT_MANIFEST,
                    ROOT / "uv.lock",
                    Path(__file__).resolve(),
                    retriever_source,
                    ROOT / "src/techqa_rag/evaluation/retrieval_metrics.py",
                )
            },
        },
        "rankings": rankings,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"Validation：{counts['total']} 題，評分分母：{counts['scored']} 題")
    for name, score in averages.items():
        print(f"{name}: {score:.4f}")
    print(f"報告：{args.output}")


if __name__ == "__main__":
    main()
