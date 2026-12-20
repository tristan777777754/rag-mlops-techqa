"""Local AI suggestions and independent manual decisions, isolated from MON-002."""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

ROOT = Path.home() / ".local/share/techqa/ai50"
TABLE = Path("reports/ai50.md")
BASE = Path.home() / "techqa-runs/train001-pairs-284/train_pairs.parquet"


def prepare(data):
    import pyarrow.parquet as pq

    if (
        sha256(BASE.read_bytes()).hexdigest()
        != "8242626790bd931e5ed207fd45448404d9d7b1f592baba98985d07bb49813d34"
    ):
        raise ValueError("Unexpected baseline")
    base = {
        p["query_id"]: p
        for p in pq.read_table(
            BASE, columns=["query_id", "positive_doc_id", "positive_chunk_id"]
        ).to_pylist()
    }
    lines = [
        s for s in TABLE.read_text(encoding="utf8").splitlines() if s.startswith("| ")
    ][1:]
    for i, (line, row) in enumerate(zip(lines, data["rows"], strict=True), 1):
        n, q, title, rating, scores, rank, confidence, reason = (
            line.strip("|").strip().split(" | ")
        )
        if int(n) != i or q != row["source_id"] or len(row["hits"]) != 5:
            raise ValueError(n)
        for h in row["hits"]:
            h["baseline"] = (
                "原片段"
                if h["chunk_id"] == base[q]["positive_chunk_id"]
                else "同文件不同段"
                if h["doc_id"] == base[q]["positive_doc_id"]
                else "不同文件"
            )
        hit = None if rank == "-" else row["hits"][int(rank) - 1]
        row.update(
            title=title,
            rating=int(rating),
            scores=list(map(int, scores.split())),
            rank=rank,
            confidence=confidence,
            reason=reason,
            comparison=hit["baseline"] if hit else "保留",
            suggested_chunk_id=hit["chunk_id"] if hit else None,
            review_status="pending",
        )
    data.update(
        schema_version=1,
        source="OpenAI Codex AI suggestions",
        retrieved_sha256=sha256((ROOT / "retrieved.json").read_bytes()).hexdigest(),
        base_sha256=sha256(BASE.read_bytes()).hexdigest(),
    )
    with (ROOT / "proposals.json").open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False)


def decide(row, choice, reviewer, digest, path):
    if not choice:
        return
    if not reviewer.strip() or choice not in ("1", "2", "3", "4", "5", "reject"):
        raise ValueError("請輸入 1–5、reject 或留空，並指定審核者")
    hit = None if choice == "reject" else row["hits"][int(choice) - 1]
    record = {
        "source": "ai_assisted_human_review",
        "proposals_sha256": digest,
        "source_id": row["source_id"],
        "reviewer": reviewer,
        "reviewed_at": datetime.now(UTC).isoformat(),
        "review_status": "approved" if hit else "rejected",
        "chosen_chunk_id": hit["chunk_id"] if hit else None,
        "comparison": hit["baseline"] if hit else None,
    }
    with path.open("x") as f:
        json.dump(record, f)
    print(record["review_status"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["prepare", "list", "show", "review"])
    p.add_argument("number", type=int, nargs="?", choices=range(1, 51))
    p.add_argument("--reviewer")
    args = p.parse_args()
    if args.action == "prepare":
        prepare(json.loads((ROOT / "retrieved.json").read_bytes()))
        return
    raw = (ROOT / "proposals.json").read_bytes()
    digest = sha256(raw).hexdigest()
    rows = json.loads(raw)["rows"]
    counts = Counter()
    if args.action in ("show", "review") and not args.number:
        p.error("指定題號 1–50")
    for i, row in enumerate(rows, 1):
        path = ROOT / f"decision-{i:02}.json"
        status = "pending"
        if path.exists():
            record = json.loads(path.read_bytes())
            if (
                record["proposals_sha256"] != digest
                or record["source_id"] != row["source_id"]
            ):
                raise ValueError("Decision mismatch")
            status = record["review_status"]
        counts[status] += 1
        if args.action != "list" and args.number != i:
            continue
        print(
            i,
            row["source_id"],
            status,
            row["title"],
            "AI",
            row["rank"],
            row["comparison"],
        )
        if args.action == "list":
            continue
        print(row["question"])
        for j, h in enumerate(row["hits"], 1):
            print(f"\n[{j}]", h["doc_id"], h["text"])
        print(
            "\nAI 建議",
            row["rank"],
            row["reason"],
            "信心",
            row["confidence"],
            "評分",
            row["rating"],
            "/ 5",
        )
        if args.action == "review" and status == "pending":
            if not args.reviewer:
                p.error("請指定 --reviewer")
            decide(
                row,
                input(
                    "最能回答且安全的片段 1–5，無合適片段 reject，Enter 暫緩 > "
                ).strip(),
                args.reviewer,
                digest,
                path,
            )
        return
    print(dict(counts), dict(Counter(r["comparison"] for r in rows)))


if __name__ == "__main__":
    main()
