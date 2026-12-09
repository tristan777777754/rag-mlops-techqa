import argparse
import json
from pathlib import Path

import yaml

from techqa_rag.evaluation.gates import quality_failures

METRIC_NAMES = {
    "recall_at_5": "Recall@5",
    "mrr_at_10": "MRR@10",
    "ndcg_at_10": "nDCG@10",
}
EVALUATION_INPUTS = (
    "data/processed/chunks.parquet",
    "data/processed/queries.parquet",
    "data/processed/qrels.parquet",
    "data/manifests/split_manifest.json",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args()

    config = yaml.safe_load(Path("configs/release.yaml").read_text(encoding="utf-8"))
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    candidate = json.loads(args.candidate.read_text(encoding="utf-8"))

    if baseline["split"] != config["evaluation_split"] or candidate["split"] != baseline["split"]:
        parser.error("Both reports must use the configured evaluation split")
    for field in ("counts", "evaluation_policy"):
        if baseline[field] != candidate[field]:
            parser.error(f"Reports differ in {field}")
    for path in EVALUATION_INPUTS:
        base_hash = baseline["run_manifest"]["sha256"].get(path)
        candidate_hash = candidate["run_manifest"]["sha256"].get(path)
        if not base_hash or base_hash != candidate_hash:
            parser.error(f"Missing or mismatched evaluation input hash: {path}")

    thresholds = {
        METRIC_NAMES[key]: value
        for key, value in config["minimum_metric_deltas"].items()
    }
    failures = quality_failures(baseline["metrics"], candidate["metrics"], thresholds)
    print("FAIL" if failures else "PASS")
    for failure in failures:
        print(failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())