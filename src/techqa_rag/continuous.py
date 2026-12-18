"""CT-001 train-only overlay. A reviewed chunk takes priority within its document."""

import json
from pathlib import Path

import pandas as pd

from techqa_rag.feedback import BUNDLE, CHUNKS, SPLIT, Store, load_pool
from techqa_rag.release.bundle import sha256


def merge_pairs(
    base: list[dict],
    labels: list[dict],
    pool: dict[str, str],
    chunks: dict[str, dict],
    train: set[str],
    *,
    audited_moves: frozenset[tuple[str, str, str]] = frozenset(),
) -> tuple[list[dict], list[dict]]:
    pairs = {r["query_id"]: r for r in base}
    if not labels or len(pairs) != len(base) or not pairs.keys() <= train:
        raise ValueError("Expected unique frozen train IDs and reviewed labels")
    changes = []
    seen = set()
    for label in labels:
        q, c = label["query_id"], label["chunk_id"]
        if q not in train or q not in pool or c not in chunks or q in seen:
            raise ValueError("Unknown, held-out or ambiguous feedback")
        if (
            label["relevance"] != 1
            or not label["evidence"]
            or any(
                e["review_status"] != "approved"
                or not e["reviewer"]
                or not e["reviewed_at"]
                for e in label["evidence"]
            )
        ):
            raise ValueError("Missing human approval")
        seen.add(q)
        old = pairs.get(q)
        chunk = chunks[c]
        if old and (
            old["query"].strip() != pool[q]
            or (
                old["positive_doc_id"] != chunk["doc_id"]
                and (q, old["positive_chunk_id"], c) not in audited_moves
            )
        ):
            raise ValueError("Document or question conflict requires review")
        previous = old["positive_chunk_id"] if old else None
        changes.append(
            {
                "query_id": q,
                "previous_chunk": previous,
                "reviewed_chunk": c,
                "action": "duplicate" if previous == c else "replace" if old else "add",
            }
        )
        pairs[q] = {
            "query_id": q,
            "query": pool[q],
            "positive_doc_id": chunk["doc_id"],
            "positive_chunk_id": c,
            "positive_text": chunk["embedding_text"],
            "label_source": "human_reviewed_feedback",
        }
    return [pairs[k] for k in sorted(pairs)], changes


def write_pairs(folder: Path, rows: list[dict], meta: dict) -> None:
    folder.mkdir()
    path = folder / "train_pairs.parquet"
    pd.DataFrame(rows).to_parquet(path, index=False)
    metadata = {**meta, "sampled_pairs": len(rows), "train_pairs_sha256": sha256(path)}
    (folder / "metadata.json").write_text(
        json.dumps(metadata, sort_keys=True, indent=2) + "\n"
    )


def prepare(root: Path, base: Path, feedback: Path, db: Path, config: dict) -> None:
    if (
        sha256(BUNDLE) != config["base_release"]
        or sha256(base) != config["base_pairs_sha256"]
    ):
        raise ValueError("Unexpected INDEX-001 release or TRAIN-001 data")
    if feedback.name != f"candidates-{sha256(feedback)}.json" or not db.is_file():
        raise ValueError("Invalid feedback fingerprint or missing review database")
    pool = load_pool()
    approved = Store(db, sha256(BUNDLE), pool).approved_snapshot()
    if approved != feedback.read_bytes():
        raise ValueError("Export does not match current approvals; re-export")
    artifact = json.loads(approved)
    labels = artifact["qrels"]
    ids = [r["chunk_id"] for r in labels]
    table = pd.read_parquet(
        CHUNKS,
        columns=["chunk_id", "doc_id", "embedding_text"],
        filters=[("chunk_id", "in", ids)],
    )
    chunks = table.set_index("chunk_id").to_dict("index")
    split = json.loads(SPLIT.read_bytes())
    train = {a["query_id"] for a in split["assignments"] if a["split"] == "train"}
    pairs, changes = merge_pairs(
        pd.read_parquet(base).to_dict("records"), labels, pool, chunks, train
    )
    meta = {
        "schema_version": 1,
        "split": "train",
        "split_manifest_sha256": sha256(SPLIT),
        "feedback_sha256": sha256(feedback),
        "base_pairs_sha256": sha256(base),
        "release_id": artifact["release_id"],
        "dataset_revision": split["dataset_revision"],
        "overlay": changes,
        "eligible_pairs": len(pairs),
        "sampling_seed": None,
    }
    groups = {a["query_id"]: a["group_id"] for a in split["assignments"]}
    # TRAIN-001 masks same-document negatives. Reject other within-group collisions.
    docs = {}
    for pair in pairs:
        group = groups[pair["query_id"]]
        doc = pair["positive_doc_id"]
        if docs.setdefault(group, doc) != doc:
            raise ValueError(
                "Multiple documents in a query group require negative review"
            )
    write_pairs(root / "feedback_dataset_v2", pairs, meta)
    sample = []
    for r in sorted(
        pairs, key=lambda r: r["label_source"] != "human_reviewed_feedback"
    ):
        if all(
            s["positive_doc_id"] != r["positive_doc_id"]
            and groups[s["query_id"]] != groups[r["query_id"]]
            for s in sample
        ):
            sample.append(r)
        if len(sample) == config["smoke_pairs"]:
            break
    if len(sample) != config["smoke_pairs"]:
        raise ValueError("Insufficient distinct smoke documents")
    write_pairs(
        root / "smoke", sample, {**meta, "sampling": "reviewed first, unique groups"}
    )
