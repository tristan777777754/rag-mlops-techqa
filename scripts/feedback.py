"""Interactive local feedback client and reviewer. Run as python -m scripts.feedback."""

import argparse
import json
import os
import re
from http.client import HTTPConnection
from pathlib import Path

import pyarrow.parquet as pq

from techqa_rag.feedback import BUNDLE, CHUNKS, Store, load_pool
from techqa_rag.release.bundle import sha256


def display(text: str) -> str:
    clean = "".join(c if c.isprintable() else " " for c in text)
    return re.sub(
        r"(?i)https?://\S+|\S+@\S+|\b(?:\d{1,3}\.){3}\d{1,3}\b|"
        r"(?:password|token|secret|api[_-]?key)\s*[:=]\s*\S+|\b\d{7,}\b",
        "[masked]",
        clean,
    )


def post(route: str, body: dict) -> dict:
    conn = HTTPConnection("127.0.0.1", 8002, timeout=30)
    try:
        conn.request(
            "POST",
            f"/v1/{route}",
            json.dumps(body).encode(),
            headers={
                "Authorization": "Bearer " + os.environ["TECHQA_FEEDBACK_TOKEN"],
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status not in (200, 201):
            raise ValueError(f"{route} failed (HTTP {response.status})")
        return json.load(response)
    finally:
        conn.close()


def collect(pool: dict[str, str], source_id: str) -> None:
    if source_id not in pool:
        raise ValueError("Choose an eligible train ID using questions")
    question = pool[source_id]
    print(display(question))
    if (
        input(
            "Save search IDs, returned chunk IDs and feedback for human review and possible training? [y/N] "
        )
        != "y"
    ):
        return
    result = post(
        "search", {"question": question, "top_k": 3, "feedback_consent": True}
    )
    if result["release_id"] != sha256(BUNDLE):
        raise ValueError("Unexpected release")
    print("Trace", result["trace_id"])
    choices = {}
    for i, hit in enumerate(result["results"], 1):
        choices[str(i)] = hit["chunk_id"]
        print(i, display(hit["text"]))
    rating = int(input("Rating 1-5 (5 best): "))
    selected = input("Relevant ranks separated by spaces, blank for none: ").split()
    if (
        not 1 <= rating <= 5
        or len(set(selected)) != len(selected)
        or not set(selected) <= choices.keys()
    ):
        raise ValueError("Invalid rating or ranks")
    print(
        post(
            "feedback",
            {
                "query_id": result["query_id"],
                "rating": rating,
                "chosen_relevant_chunk_ids": [choices[i] for i in selected],
            },
        )
    )


def review(store: Store, reviewer: str, feedback_id: str | None = None) -> None:
    pending = [
        row
        for row in store.rows()
        if row["review_status"] == "pending"
        and (feedback_id is None or row["feedback_id"] == feedback_id)
    ]
    if not pending:
        print("No pending feedback")
        return
    if sha256(CHUNKS) != json.loads(BUNDLE.read_bytes())["chunks_sha256"]:
        raise ValueError("Chunk fingerprint mismatch")
    row = min(pending, key=lambda r: r["timestamp"])
    print("Feedback", row["feedback_id"], "Rating", row["rating"])
    print(row["source_id"], display(store.pool[row["source_id"]]))
    hits = row["hits"]
    records = (
        pq.read_table(
            CHUNKS, columns=["chunk_id", "text"], filters=[("chunk_id", "in", hits)]
        ).to_pylist()
        if hits
        else []
    )
    text = {r["chunk_id"]: r["text"] for r in records}
    if set(hits) != text.keys():
        raise ValueError("Missing review evidence")
    for hit in hits:
        mark = "[selected]" if hit in row["chosen_relevant_chunk_ids"] else "[other]"
        print(mark, hit, display(text[hit]))
    decision = input(
        "All selected passages relevant and safe? approved / rejected / Enter to defer: "
    )
    if not decision:
        return
    if decision not in ("approved", "rejected"):
        raise ValueError("Invalid decision")
    store.review(row["feedback_id"], reviewer, decision)
    print(row["feedback_id"], decision)


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("questions")
    commands.add_parser("submit").add_argument("source_id")
    review_cmd = commands.add_parser("review")
    review_cmd.add_argument("reviewer")
    review_cmd.add_argument("--feedback-id")
    commands.add_parser("list")
    commands.add_parser("export")
    args = parser.parse_args()
    pool = load_pool()
    if args.action == "questions":
        for key in sorted(pool)[:10]:
            print(key, display(pool[key]))
    elif args.action == "submit":
        collect(pool, args.source_id)
    else:
        store = Store(Path(os.environ["TECHQA_FEEDBACK_DB"]), sha256(BUNDLE), pool)
        if args.action == "list":
            for row in store.rows():
                print(json.dumps(row))
        elif args.action == "review":
            review(store, args.reviewer, args.feedback_id)
        else:
            print(store.export())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from None
