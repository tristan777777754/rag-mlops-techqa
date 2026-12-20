"""Retrieve five chunks for each of 50 frozen training queries, without user feedback writes."""

import json
import os
import random
import re
from itertools import islice
from pathlib import Path

import pyarrow.parquet as pq
import yaml

from techqa_rag.feedback import BUNDLE, CHUNKS, SPLIT, load_pool
from techqa_rag.release.bundle import load_bundle, sha256

ROOT = Path.home() / ".local/share/techqa/ai50"


def scrub(text):
    clean = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    clean = re.sub(r"(?i)(?<!\S)-(?:p|u|user|password|pwd)\s+\S+", "[masked]", clean)
    return re.sub(
        r"(?i)https?://\S+|\S+@\S+|(?:password|passwd|pwd|user(?:name)?|token|secret|api[_-]?key)\s*[:=]\s*\S+|\b\d{7,}\b|\b(?:\d{1,3}\.){3}\d{1,3}\b",
        "[masked]",
        clean,
    )


def main():
    pool = load_pool()
    config = yaml.safe_load(Path("configs/ct.yaml").read_bytes())
    base = Path.home() / "techqa-runs/train001-pairs-284/train_pairs.parquet"
    if (
        sha256(base) != config["base_pairs_sha256"]
        or sha256(BUNDLE) != config["base_release"]
    ):
        raise ValueError("Unexpected inputs")
    groups = {
        r["query_id"]: r["group_id"]
        for r in json.loads(SPLIT.read_bytes())["assignments"]
        if r["split"] == "train"
    }
    ids = sorted(
        (
            set(pq.read_table(base, columns=["query_id"])["query_id"].to_pylist())
            & pool.keys()
        )
        - {"DEV_Q011"}
    )
    random.Random(42).shuffle(ids)
    chosen = {}
    for q in ids:
        chosen.setdefault(groups[q], q)
    index = load_bundle(
        BUNDLE,
        embeddings=Path(
            os.environ.get(
                "TECHQA_INDEX_DIR", Path.home() / "techqa-runs/minilm-base.WP7SOB"
            )
        )
        / "embeddings.parquet",
        chunks=CHUNKS,
        raw_snapshot=Path("data/manifests/raw_snapshot.json"),
        split_manifest=SPLIT,
        local_files_only=True,
    )
    rows = []
    for q in list(chosen.values())[:50]:
        hits = [
            {"chunk_id": h.chunk_id, "doc_id": h.doc_id, "score": float(h.score)}
            for h in islice(index.search(pool[q]), 5)
        ]
        rows.append({"source_id": q, "question": scrub(pool[q]), "hits": hits})
    keys = [h["chunk_id"] for r in rows for h in r["hits"]]
    texts = {
        r["chunk_id"]: scrub(r["text"])
        for r in pq.read_table(
            CHUNKS, columns=["chunk_id", "text"], filters=[("chunk_id", "in", keys)]
        ).to_pylist()
    }
    for r in rows:
        for h in r["hits"]:
            h["text"] = texts[h["chunk_id"]]
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (ROOT / "retrieved.json").open("x") as f:
        json.dump(
            {
                "split": "train",
                "seed": 42,
                "eligible": len(ids),
                "groups": len(chosen),
                "release_id": sha256(BUNDLE),
                "bundle": json.loads(BUNDLE.read_bytes()),
                "rows": rows,
            },
            f,
        )
    print(len(ids), len(chosen), len(rows), len(keys), sha256(ROOT / "retrieved.json"))


if __name__ == "__main__":
    main()
