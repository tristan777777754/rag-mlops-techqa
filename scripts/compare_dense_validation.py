"""Compare per-query recall in two dense validation reports."""

import argparse
import json
from collections import Counter
from pathlib import Path

DATA_INPUTS = (
    "data/processed/chunks.parquet",
    "data/processed/queries.parquet",
    "data/processed/qrels.parquet",
    "data/manifests/split_manifest.json",
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    baseline, candidate = (
        json.loads(path.read_text(encoding="utf-8"))
        for path in (args.baseline, args.candidate)
    )
    for report in (baseline, candidate):
        if report["split"] != "val" or report["retriever"] != "dense":
            parser.error("Both reports must be from dense validation.")
    before_hashes = baseline["run_manifest"]["sha256"]
    after_hashes = candidate["run_manifest"]["sha256"]
    if any(before_hashes[path] != after_hashes[path] for path in DATA_INPUTS):
        parser.error("The reports use different validation inputs.")
    if baseline["evaluation_policy"] != candidate["evaluation_policy"]:
        parser.error("The reports use different evaluation policies.")

    before, after = (
        {
            row["query_id"]: row
            for row in report["rankings"]
            if row["known_relevant_doc_ids"]
        }
        for report in (baseline, candidate)
    )
    if before.keys() != after.keys() or any(
        set(row["known_relevant_doc_ids"])
        != set(after[query_id]["known_relevant_doc_ids"])
        for query_id, row in before.items()
    ):
        parser.error("The scored queries or their known relevant documents differ.")

    print("metric\tquery_id\tbaseline\tcandidate\tchange")
    for metric in ("Recall@1", "Recall@10"):
        counts = Counter()
        for query_id, row in sorted(before.items()):
            original = row["metrics"][metric]
            tuned = after[query_id]["metrics"][metric]
            if original == tuned:
                counts["unchanged"] += 1
                continue
            change = "down" if tuned < original else "up"
            counts[change] += 1
            print(f"{metric}\t{query_id}\t{original:g}\t{tuned:g}\t{change}")
        print(
            f"{metric} summary: down={counts['down']}, up={counts['up']}, "
            f"unchanged={counts['unchanged']}"
        )


if __name__ == "__main__":
    main()
