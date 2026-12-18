"""Local, single-user feedback for the pinned INDEX-001 training pool."""

import json
import re
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from techqa_rag.release.bundle import sha256 as file_hash

BUNDLE = Path("reports/index_001/bundle.json")
SPLIT = Path("data/manifests/split_manifest.json")
CHUNKS = Path("data/processed/chunks.parquet")


def train_pool(records: list[dict], assignments: list[dict]) -> dict[str, str]:
    groups = {}
    ids = set()
    for row in assignments:
        group, split = row["group_id"], row["split"]
        if row["query_id"] in ids or groups.setdefault(group, split) != split:
            raise ValueError("Duplicate ID or cross-split group")
        ids.add(row["query_id"])
    if ids != {r["id"] for r in records} or len(records) != len(ids):
        raise ValueError("Source IDs differ from frozen assignments")
    train = {r["query_id"] for r in assignments if r["split"] == "train"}
    pool = {
        r["id"]: r["question"].strip()
        for r in records
        if r["id"] in train and not r["is_impossible"]
    }
    counts = Counter(pool.values())
    return {k: v for k, v in pool.items() if counts[v] == 1 and 0 < len(v) <= 1000}


def load_pool() -> dict[str, str]:
    bundle = json.loads(BUNDLE.read_bytes())
    if file_hash(SPLIT) != bundle["split_manifest_sha256"]:
        raise ValueError("Split fingerprint mismatch")
    split = json.loads(SPLIT.read_bytes())
    source = Path("data/raw/TechQA-RAG-Eval") / split["dataset_revision"] / "train.json"
    raw = source.read_bytes()
    if sha256(raw).hexdigest() != split["source_questions_sha256"]:
        raise ValueError("Source fingerprint mismatch")
    return train_pool(json.loads(raw), split["assignments"])


def now() -> str:
    return datetime.now(UTC).isoformat()


class Store:
    def __init__(self, path: Path, release: str, pool: dict[str, str]):
        self.path, self.release, self.pool = path, release, pool
        self.sources = {question: key for key, question in pool.items()}
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            path.touch(mode=0o600, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS searches(
                  query_id TEXT PRIMARY KEY, trace_id TEXT UNIQUE NOT NULL,
                  source_id TEXT NOT NULL, release_id TEXT NOT NULL,
                  hits TEXT NOT NULL, consent_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS feedback(
                  feedback_id TEXT PRIMARY KEY, query_id TEXT UNIQUE NOT NULL REFERENCES searches,
                  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
                  chosen TEXT NOT NULL, timestamp TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reviews(
                  feedback_id TEXT PRIMARY KEY REFERENCES feedback, reviewer TEXT NOT NULL,
                  review_status TEXT NOT NULL CHECK(review_status IN ('approved','rejected')),
                  reviewed_at TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def record(self, query_id: str, question: str, hits: list[str]) -> str:
        trace = str(uuid4())
        with self.connect() as db:
            db.execute(
                "INSERT INTO searches VALUES(?,?,?,?,?,?)",
                (
                    query_id,
                    trace,
                    self.sources[question],
                    self.release,
                    json.dumps(hits),
                    now(),
                ),
            )
        return trace

    def submit(self, query_id: str, rating: int, chosen: list[str]) -> str:
        fid = str(uuid4())
        with self.connect() as db:
            row = db.execute(
                "SELECT hits FROM searches WHERE query_id=? AND release_id=?",
                (query_id, self.release),
            ).fetchone()
            if row is None:
                raise LookupError("Unknown search for this release")
            if len(set(chosen)) != len(chosen) or not set(chosen) <= set(
                json.loads(row["hits"])
            ):
                raise ValueError("Select distinct chunks returned by this search")
            db.execute(
                "INSERT INTO feedback VALUES(?,?,?,?,?)",
                (fid, query_id, rating, json.dumps(chosen), now()),
            )
        return fid

    def rows(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT * FROM searches JOIN feedback USING(query_id)
                LEFT JOIN reviews USING(feedback_id) WHERE release_id=? ORDER BY feedback_id""",
                (self.release,),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["hits"] = json.loads(item["hits"])
            chosen = json.loads(item.pop("chosen"))
            if item["source_id"] not in self.pool or not set(chosen) <= set(
                item["hits"]
            ):
                raise ValueError("Invalid training provenance")
            item["chosen_relevant_chunk_ids"] = chosen
            item["review_status"] = item["review_status"] or "pending"
            result.append(item)
        return result

    def review(self, fid: str, reviewer: str, decision: str) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", reviewer):
            raise ValueError("Use a pseudonymous reviewer ID")
        row = next((r for r in self.rows() if r["feedback_id"] == fid), None)
        if not row or row["review_status"] != "pending":
            raise ValueError("Expected pending feedback")
        if decision == "approved" and not row["chosen_relevant_chunk_ids"]:
            raise ValueError("Approval requires a relevant chunk")
        with self.connect() as db:
            db.execute(
                "INSERT INTO reviews VALUES(?,?,?,?)", (fid, reviewer, decision, now())
            )

    def approved_snapshot(self) -> bytes:
        if file_hash(BUNDLE) != self.release or self.pool != load_pool():
            raise ValueError("Training pool or release changed")
        bundle = json.loads(BUNDLE.read_bytes())
        if file_hash(CHUNKS) != bundle["chunks_sha256"]:
            raise ValueError("Chunk fingerprint mismatch")
        labels = {}
        for row in self.rows():
            if row["review_status"] != "approved":
                continue
            for chunk in row["chosen_relevant_chunk_ids"]:
                labels.setdefault((row["source_id"], chunk), []).append(
                    {
                        k: row[k]
                        for k in (
                            "feedback_id",
                            "trace_id",
                            "query_id",
                            "timestamp",
                            "reviewer",
                            "reviewed_at",
                            "consent_at",
                            "review_status",
                        )
                    }
                )
        if not labels:
            raise ValueError("No approved labels")
        artifact = {
            "schema_version": 1,
            "split": "train",
            "release_id": self.release,
            "label_policy": "human_reviewed_positive_chunk_candidates",
            "bundle": bundle,
            "qrels": [
                {"query_id": q, "chunk_id": c, "relevance": 1, "evidence": labels[q, c]}
                for q, c in sorted(labels)
            ],
        }
        return (json.dumps(artifact, sort_keys=True, indent=2) + "\n").encode()

    def export(self) -> Path:
        data = self.approved_snapshot()
        target = self.path.parent / f"candidates-{sha256(data).hexdigest()}.json"
        try:
            with target.open("xb") as stream:
                stream.write(data)
        except FileExistsError:
            if target.read_bytes() != data:
                raise ValueError("Existing artifact differs") from None
        return target
