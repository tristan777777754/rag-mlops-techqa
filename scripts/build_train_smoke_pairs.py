"""Build deterministic TRAIN-001 smoke pairs from the frozen train split."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import pandas as pd


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def answer_position(text: str, row) -> tuple[int, int]:
    marker = "\n\nText:\n"
    body_start = text.find(marker) + len(marker) if marker in text else 0
    positions = set()
    for base in {0, body_start}:
        start = base + row.answer_span_start
        end = base + row.answer_span_end
        if not 0 <= start < end <= len(text):
            continue
        span = text[start:end]
        if any(
            sha256(value.encode("utf-8")).hexdigest() == row.original_answer_sha256
            for value in (span, span.strip())
        ):
            positions.add((len(normalize(text[:start])), len(normalize(text[:end]))))
    if len(positions) != 1:
        raise ValueError(f"Unable to verify answer span for {row.query_id}")
    return positions.pop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--all-pairs", action="store_true", help="Use all eligible pairs"
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("--output must be a new directory")

    root = Path("data/processed")
    manifest_bytes = Path("data/manifests/split_manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    train_ids = {
        row["query_id"] for row in manifest["assignments"] if row["split"] == "train"
    }
    queries = pd.read_parquet(
        root / "queries.parquet", columns=["query_id", "question", "is_impossible"]
    )
    queries = queries[
        queries["query_id"].isin(train_ids) & queries["is_impossible"].eq(False)
    ]
    questions = queries.set_index("query_id")["question"]
    qrels = pd.read_parquet(root / "qrels.parquet", filters=[("relevance", ">", 0)])
    qrels = qrels[
        qrels["query_id"].isin(questions.index)
        & qrels["label_source"].eq("original_techqa_human_annotated")
        & qrels["label_status"].eq("accepted_after_source_and_span_alignment")
    ]
    doc_ids = sorted(qrels["doc_id"].unique())
    documents = pd.read_parquet(
        root / "documents.parquet",
        columns=["doc_id", "text"],
        filters=[("doc_id", "in", doc_ids)],
    ).set_index("doc_id")["text"]
    chunks = pd.read_parquet(
        root / "chunks.parquet",
        columns=["doc_id", "chunk_id", "start_char", "end_char", "embedding_text"],
        filters=[("doc_id", "in", doc_ids)],
    ).groupby("doc_id")
    if not questions.index.is_unique or not documents.index.is_unique:
        raise ValueError("Expected unique query and document IDs")
    pairs = []
    for row in qrels.itertuples(index=False):
        start, end = answer_position(documents.at[row.doc_id], row)
        if row.doc_id not in chunks.groups:
            continue
        candidates = chunks.get_group(row.doc_id)
        covered = candidates[
            candidates["start_char"].le(start) & candidates["end_char"].ge(end)
        ]
        if covered.empty:
            continue
        chunk = covered.sort_values(["start_char", "chunk_id"]).iloc[0]
        pairs.append(
            {
                "query_id": row.query_id,
                "query": questions.at[row.query_id],
                "positive_doc_id": row.doc_id,
                "positive_chunk_id": chunk["chunk_id"],
                "positive_text": chunk["embedding_text"],
                "label_source": row.label_source,
            }
        )

    if len(pairs) != 284:
        raise ValueError(
            f"Expected 284 eligible pairs on the frozen data, got {len(pairs)}"
        )
    eligible = pd.DataFrame(pairs).sort_values(["query_id", "positive_chunk_id"])
    if not eligible["query_id"].is_unique:
        raise ValueError("Expected one selected chunk per query")
    seed = 42
    selected = (
        eligible
        if args.all_pairs
        else eligible.sample(n=80, random_state=seed).sort_values("query_id")
    )

    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output / "train_pairs.parquet"
    selected.to_parquet(output, index=False)
    metadata = {
        "split": "train",
        "split_manifest_sha256": sha256(manifest_bytes).hexdigest(),
        "eligible_pairs": len(eligible),
        "sampled_pairs": len(selected),
        "sampling_seed": None if args.all_pairs else seed,
        "train_pairs_sha256": sha256(output.read_bytes()).hexdigest(),
    }
    (args.output / "metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Eligible pairs: {len(eligible)}")
    print(f"Selected pairs: {len(selected)}")
    print(f"Training pairs: {output}")


if __name__ == "__main__":
    main()
