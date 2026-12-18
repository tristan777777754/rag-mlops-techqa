"""Manual CT-001 pipeline. Smoke is the default. No release pointer writes."""

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import mkdtemp

import yaml

from scripts.check_quality_gate import EVALUATION_INPUTS
from techqa_rag.continuous import prepare
from techqa_rag.feedback import BUNDLE
from techqa_rag.release.bundle import sha256

HOME = Path.home()
BASE_REPORT = Path("reports/baselines/dense_val.json")
TRACKER = HOME / "techqa-mlflow"


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def write(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def run(*args, cwd=None, timeout=300):
    subprocess.run(args, cwd=cwd, check=True, timeout=timeout)


def check_inputs(bundle: dict) -> None:
    baseline = read(BASE_REPORT)
    for name in EVALUATION_INPUTS:
        if sha256(Path(name)) != baseline["run_manifest"]["sha256"][name]:
            raise ValueError(f"Frozen input changed: {name}")
    dense = yaml.safe_load(Path("configs/dense.yaml").read_bytes())
    if (
        dense["model_id"] != bundle["model_id"]
        or dense["revision"] != bundle["model_revision"]
    ):
        raise ValueError("Base model differs from pinned release")
    if (
        baseline["run_manifest"]["dense"]["index_manifest"]["index_version"]
        != bundle["index_version"]
    ):
        raise ValueError("Unexpected reference index")


def check_index(
    index: dict, bundle: dict, weights: str, embeddings: str, full: bool
) -> None:
    if (
        not index.get("local_checkpoint")
        or index["model_revision"] != weights
        or index["embeddings_sha256"] != embeddings
        or index["index_version"] != embeddings
        or any(
            index[k] != bundle[k]
            for k in (
                "chunks_sha256",
                "chunker_version",
                "embedding_dim",
                "max_seq_length",
                "normalized_embeddings",
            )
        )
    ):
        raise ValueError("Incompatible candidate checkpoint and index")
    if full and (
        index["requested_limit"] is not None
        or index["indexed_chunk_count"] != index["corpus_chunk_count"]
        or index["indexed_chunk_count"] != bundle["indexed_chunk_count"]
    ):
        raise ValueError("Full validation requires all chunks")


def gate(root: Path, full: bool) -> dict:
    if not full:
        from techqa_rag.retrieval.dense import DenseIndex

        index = DenseIndex(root / "embeddings.parquet", local_files_only=True)
        hit = next(index.search("Synthetic retrieval smoke probe"))
        if not math.isfinite(hit.score):
            raise ValueError("Invalid smoke retrieval")
        return {
            "status": "BLOCKED",
            "reason": "Partial smoke index. No validation score or registration.",
        }
    candidate = root / "validation.json"
    run(
        sys.executable,
        "-m",
        "scripts.run_baseline",
        "--retriever",
        "dense",
        "--split",
        "val",
        "--embeddings",
        root / "embeddings.parquet",
        "--output",
        candidate,
        timeout=1800,
    )
    current, base = read(candidate), read(BASE_REPORT)
    for report in (current, base):
        if report["split"] != "val" or not all(
            math.isfinite(v) for v in report["metrics"].values()
        ):
            raise ValueError("Invalid validation metrics")

    def denominator(report):
        return [
            (r["query_id"], sorted(r["known_relevant_doc_ids"]))
            for r in report["rankings"]
        ]

    if denominator(current) != denominator(base):
        raise ValueError("Validation supervision differs")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.check_quality_gate",
            "--baseline",
            BASE_REPORT,
            "--candidate",
            candidate,
            "--candidate-weights",
            root / "model/checkpoint/model.safetensors",
            "--candidate-index-manifest",
            root / "embeddings.manifest.json",
        ],
        check=False,
        stdout=subprocess.PIPE,
        text=True,
        timeout=120,
    )
    lines = result.stdout.splitlines()
    if not lines or (result.returncode, lines[0]) not in {(0, "PASS"), (1, "FAIL")}:
        raise RuntimeError("Quality gate could not validate reports")
    return {
        "status": lines[0],
        "failures": lines[1:],
        "split": "val",
        "counts": current["counts"],
        "metrics": current["metrics"],
        "baseline": base["metrics"],
        "validation_sha256": sha256(candidate),
    }


def copy_v3(dataset: Path, config: dict) -> None:
    from scripts.build_feedback_v3 import OUTPUT, approvals
    from techqa_rag.feedback import load_pool

    src = OUTPUT / "feedback_dataset_v3"
    dataset.mkdir()
    for name, expected in {
        "metadata.json": "5dbdc7ef16dd8db6dc8994f9a66a2a391065b576c949297ec830fc401f392b3b",
        "train_pairs.parquet": "1bdbf4d4a2a8176fe2d54d74bb13a9f5b6bb539b924c33159bdedac0e6aaccbb",
        "approvals.json": "5ce0699bb7be9c8541b1d6b6b5c96da8f269dd3c14f818f4e2d6e0a894adf806",
    }.items():
        target = dataset / name
        shutil.copyfile(src / name, target)
        if sha256(target) != expected:
            raise ValueError(f"V3 fingerprint mismatch: {name}")
    meta = read(dataset / "metadata.json")
    if (
        meta["release_id"] != sha256(BUNDLE)
        or meta["release_id"] != config["base_release"]
        or meta["base_pairs_sha256"] != config["base_pairs_sha256"]
        or read(dataset / "approvals.json")
        != approvals(load_pool(), meta["release_id"])
    ):
        raise ValueError("V3 release or approval mismatch")


def pipeline(args, root: Path) -> None:
    config = yaml.safe_load(Path("configs/ct.yaml").read_bytes())
    bundle = read(BUNDLE)
    check_inputs(bundle)
    if sha256(TRACKER / "uv.lock") != config["mlflow_lock_sha256"]:
        raise ValueError("Unexpected MLflow environment")
    run("uv", "sync", "--check", "--locked", cwd=TRACKER)
    key = "dataset_v3" if args.v3 else "dataset_v2"
    dataset = root / f"feedback_{key}"
    encoder = sys.executable
    if args.cuda:
        encoder = HOME / ".cache/techqa/ctgpu/bin/python"
        freeze = subprocess.check_output(["uv", "pip", "freeze", "--python", encoder])
        if freeze != Path("configs/ct_gpu_requirements.txt").read_bytes():
            raise ValueError("CUDA environment differs from pinned versions")
    if args.v3:
        copy_v3(dataset, config)
    else:
        feedback = args.feedback
        if feedback is None:
            feedbacks = list(args.db.parent.glob("candidates-*.json"))
            if len(feedbacks) != 1:
                raise ValueError("Specify one current approved export with --feedback")
            feedback = feedbacks[0]
        prepare(root, args.base, feedback, args.db, config)
    run("dvc", "init", "--no-scm", cwd=root)
    run("dvc", "add", dataset.name, cwd=root)
    dvc = root / f"feedback_{key}.dvc"
    version = yaml.safe_load(dvc.read_bytes())["outs"][0]["md5"]
    if args.v3 and version != "b73bc90299d52f9bdb4faa29f582a006.dir":
        raise ValueError("V3 DVC mismatch")
    print(key, version, flush=True)
    pairs = dataset if args.full else root / "smoke"
    source_files = [
        Path(__file__),
        Path("scripts/ct_tracking.py"),
        Path("configs/ct_gpu_requirements.txt"),
        Path("scripts/build_feedback_v3.py"),
        Path("scripts/ct_local.sh"),
        Path("scripts/train_embedding_smoke.py"),
        Path("scripts/embed_corpus.py"),
        Path("scripts/run_baseline.py"),
        Path("scripts/check_quality_gate.py"),
        Path("uv.lock"),
        *sorted(Path("src/techqa_rag").rglob("*.py")),
    ]
    info = {
        "schema_version": 1,
        "mode": "full" if args.full else "smoke",
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "sources": {
            str(p.relative_to(Path.cwd()) if p.is_absolute() else p): sha256(p)
            for p in source_files
        },
        key: version,
        f"{key}_sha256": sha256(dataset / "train_pairs.parquet"),
        "pairs": read(pairs / "metadata.json"),
        "ct": config,
        "baseline_sha256": sha256(BASE_REPORT),
        "bundle": bundle,
        "thresholds": yaml.safe_load(Path("configs/release.yaml").read_bytes()),
        "dense": yaml.safe_load(Path("configs/dense.yaml").read_bytes()),
    }
    write(root / "pipeline.json", info)
    run(
        sys.executable,
        "-m",
        "scripts.train_embedding_smoke",
        "--pairs",
        pairs / "train_pairs.parquet",
        "--output",
        root / "model",
        timeout=3600 if args.full else 300,
    )
    checkpoint = root / "model/checkpoint"
    if read(root / "model/smoke_run.json")["seed"] != config["seed"]:
        raise ValueError("Training seed differs from recipe")
    embeddings = root / "embeddings.parquet"
    limit = [] if args.full else ["--limit", str(config["smoke_chunks"])]
    run(
        encoder,
        "-m",
        "scripts.embed_corpus",
        *(["--cuda"] if args.cuda else []),
        "--checkpoint",
        checkpoint,
        "--output",
        embeddings,
        *limit,
        timeout=21600 if args.full else 300,
    )
    index = read(root / "embeddings.manifest.json")
    check_index(
        index,
        bundle,
        sha256(checkpoint / "model.safetensors"),
        sha256(embeddings),
        args.full,
    )
    result = gate(root, args.full)
    write(root / "gate.json", result)
    print("Gate", result, flush=True)
    run(TRACKER / ".venv/bin/python", "-m", "scripts.ct_tracking", root, timeout=600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full",
        action="store_true",
        help="Full CPU training and corpus rebuild; potentially several hours",
    )
    parser.add_argument("--feedback", type=Path)
    parser.add_argument(
        "--db",
        type=Path,
        default=HOME / ".local/share/techqa/feedback/feedback.sqlite3",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=HOME / "techqa-runs/train001-pairs-284/train_pairs.parquet",
    )
    parser.add_argument("--v3", action="store_true")
    parser.add_argument("--cuda", action="store_true", help="CUDA corpus encoding only")
    args = parser.parse_args()
    if (args.v3 and (not args.full or args.feedback)) or (args.cuda and not args.full):
        parser.error("--v3 and --cuda require --full; --v3 cannot use --feedback")
    parent = HOME / "techqa-runs/ct-001"
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(prefix="run-", dir=parent))
    print("Run:", root, flush=True)
    try:
        pipeline(args, root)
    except Exception as exc:
        write(root / "failure.json", {"error": type(exc).__name__, "message": str(exc)})
        raise


if __name__ == "__main__":
    main()
