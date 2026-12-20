"""Build the pinned five-review CT-001 snapshot. No training or release changes."""

import csv
import json
import os
import subprocess
from pathlib import Path

import pandas as pd
import yaml

from scripts.freeze_data002_split import digest, group_queries
from scripts.review_ai50 import BASE, ROOT
from techqa_rag.continuous import merge_pairs, write_pairs
from techqa_rag.feedback import BUNDLE, CHUNKS, SPLIT, Store, load_pool
from techqa_rag.release.bundle import sha256

MON = "98ade9e302c3284ce0ff1910e84452f473e1d8360fe9fb0dbda1817c993d08eb"
PROPOSALS = "5e133da9df7e6004fff6fa26e4267955a98ec7ee5a671b03b84bbe7b03dfbc09"
DECISIONS = "2dbe41f7849b228c10aa8c9909a7651b5ee5a66f31c4f9f5e870d83d176ac974"
OUTPUT = Path.home() / "techqa-runs/ct-001/dataset-v3"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def approvals(pool, release):
    folder = ROOT.parent / "feedback"
    db = folder / "feedback.sqlite3"
    raw = (folder / f"candidates-{MON}.json").read_bytes()
    check(
        db.is_file()
        and digest(raw) == MON
        and Store(db, release, pool).approved_snapshot() == raw,
        "MON approval mismatch",
    )
    labels = json.loads(raw)["qrels"]
    labels[0]["source"] = "MON-002"
    proposals = (ROOT / "proposals.json").read_bytes()
    data = json.loads(proposals)
    check(
        digest(proposals) == PROPOSALS
        and data["release_id"] == release
        and data["split"] == "train"
        and data["base_sha256"] == sha256(BASE),
        "AI snapshot mismatch",
    )
    decisions = {
        i: (ROOT / f"decision-{i}.json").read_bytes() for i in (29, 33, 47, 48)
    }
    check(digest(b"".join(decisions.values())) == DECISIONS, "Changed decisions")
    for i, raw in decisions.items():
        d = json.loads(raw)
        row = data["rows"][i - 1]
        q, c = d["source_id"], d["chosen_chunk_id"]
        check(
            d["proposals_sha256"] == PROPOSALS
            and q == row["source_id"]
            and c in {h["chunk_id"] for h in row["hits"]}
            and d["review_status"] == "approved",
            "Invalid review",
        )
        labels.append(
            {
                "query_id": q,
                "chunk_id": c,
                "source": d["source"],
                "relevance": 1,
                "evidence": [d],
            }
        )
    return labels


def audit_groups(records, review, expected, additions):
    check(group_queries(records, review) == expected, "Frozen group mismatch")
    augmented = [
        {**r, "contexts": [*r["contexts"], *additions.get(r["id"], [])]}
        for r in records
    ]
    check(
        group_queries(augmented, review) == expected, "New document links frozen groups"
    )


def build():
    cfg = yaml.safe_load(Path("configs/ct.yaml").read_bytes())
    release = sha256(BUNDLE)
    check(
        release == cfg["base_release"] and sha256(BASE) == cfg["base_pairs_sha256"],
        "Base mismatch",
    )
    pool = load_pool()
    labels = approvals(pool, release)
    split = json.loads(SPLIT.read_bytes())
    train = {a["query_id"] for a in split["assignments"] if a["split"] == "train"}
    groups = {a["query_id"]: a["group_id"] for a in split["assignments"]}
    base = pd.read_parquet(BASE).to_dict("records")
    old = {r["query_id"]: r for r in base}
    ids = {r["query_id"] for r in labels}
    check(
        len(ids) == len(labels) == 5 and ids <= train & pool.keys() & old.keys(),
        "Invalid training IDs",
    )
    chunks = (
        pd.read_parquet(
            CHUNKS, filters=[("chunk_id", "in", [r["chunk_id"] for r in labels])]
        )
        .set_index("chunk_id")
        .to_dict("index")
    )
    docs = (
        pd.read_parquet(
            CHUNKS.with_name("documents.parquet"),
            filters=[("doc_id", "in", [h["doc_id"] for h in chunks.values()])],
        )
        .set_index("doc_id")
        .to_dict("index")
    )
    additions = {}
    moves = set()
    for label in labels:
        q, c = label["query_id"], label["chunk_id"]
        doc = chunks[c]["doc_id"]
        name, text = docs[doc]["source_filename"], docs[doc]["text"]
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        check(
            digest((name + "\n" + digest(normalized.encode())).encode()) == doc,
            "Document hash mismatch",
        )
        additions[q] = [{"filename": name, "text": text}]
        if old[q]["positive_doc_id"] != doc:
            check(
                label["source"] == "ai_assisted_human_review"
                and label["evidence"][0]["comparison"] == "不同文件",
                "Unreviewed document change",
            )
            moves.add((q, old[q]["positive_chunk_id"], c))
    review = CHUNKS.with_name("near_duplicate_review.csv")
    check(
        sha256(review) == split["near_duplicate_review_sha256"],
        "Near duplicate review changed",
    )
    source = Path("data/raw/TechQA-RAG-Eval") / split["dataset_revision"] / "train.json"
    with review.open(encoding="utf-8-sig", newline="") as f:
        audit_groups(
            json.loads(source.read_bytes()), list(csv.DictReader(f)), groups, additions
        )
    pairs, changes = merge_pairs(
        base, labels, pool, chunks, train, audited_moves=frozenset(moves)
    )
    seen = {}
    for r in pairs:
        doc = r["positive_doc_id"]
        check(
            seen.setdefault(groups[r["query_id"]], doc) == doc,
            "Multiple positives in group",
        )
    check(
        len(pairs) == 284
        and len(moves) == 3
        and all(x["action"] == "replace" for x in changes),
        "Unexpected overlay",
    )
    OUTPUT.mkdir(parents=True, exist_ok=False)
    folder = OUTPUT / "feedback_dataset_v3"
    evidence = json.dumps(labels, sort_keys=True, indent=2).encode() + b"\n"
    meta = {
        "schema_version": 1,
        "dataset_version": 3,
        "split": "train",
        "split_manifest_sha256": sha256(SPLIT),
        "dataset_revision": split["dataset_revision"],
        "base_pairs_sha256": sha256(BASE),
        "release_id": release,
        "bundle": json.loads(BUNDLE.read_bytes()),
        "feedback_sha256": digest(evidence),
        "mon_sha256": MON,
        "proposals_sha256": PROPOSALS,
        "decisions_sha256": DECISIONS,
        "overlay": changes,
        "eligible_pairs": len(pairs),
        "sampling_seed": None,
        "audit": {
            "unchanged_frozen_groups": True,
            "cross_document": len(moves),
            "train_only": True,
        },
        "git_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "sources": {
            str(p): sha256(Path(p))
            for p in (
                "scripts/build_feedback_v3.py",
                "src/techqa_rag/continuous.py",
                "configs/ct.yaml",
                "uv.lock",
            )
        },
    }
    write_pairs(folder, pairs, meta)
    (folder / "approvals.json").write_bytes(evidence)
    check(
        pd.read_parquet(folder / "train_pairs.parquet").to_dict("records") == pairs,
        "Readback failed",
    )
    for args in (["init", "--no-scm"], ["add", folder.name], ["status"]):
        subprocess.run(["dvc", *args], cwd=OUTPUT, check=True)
    print(folder, sha256(folder / "train_pairs.parquet"))


if __name__ == "__main__":
    os.umask(0o077)
    build()
