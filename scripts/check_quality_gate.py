import argparse
import hashlib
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
    parser.add_argument("--candidate-weights", type=Path, required=True)
    parser.add_argument("--candidate-index-manifest", type=Path, required=True)
    args = parser.parse_args()

    config = yaml.safe_load(Path("configs/release.yaml").read_text(encoding="utf-8"))
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    candidate = json.loads(args.candidate.read_text(encoding="utf-8"))

    try:
        index_manifest = json.loads(
            args.candidate_index_manifest.read_text(encoding="utf-8")
        )
        evaluated_index = candidate["run_manifest"]["dense"]["index_manifest"]
        expected_hash = index_manifest["model_revision"]
        if index_manifest != evaluated_index:
            parser.error("Candidate index manifest differs from the evaluated index")
        with args.candidate_weights.open("rb") as stream:
            weights_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"Cannot validate candidate model/index pair: {exc}")
    if weights_sha256 != expected_hash:
        parser.error(
            "Candidate weights do not match the checkpoint used to build the index"
        )

    if (
        baseline["split"] != config["evaluation_split"]
        or candidate["split"] != baseline["split"]
    ):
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
