"""Import completed TRAIN-001 runs into a local MLflow experiment."""

import argparse
import json
from hashlib import file_digest
from pathlib import Path

import mlflow

REPORT_FILES = ("smoke_run.json", "dense_val.json", "embeddings.manifest.json")


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def import_run(run_dir: Path, experiment_id: str) -> None:
    training, validation, index = (
        json.loads((run_dir / name).read_text(encoding="utf-8"))
        for name in REPORT_FILES
    )
    checkpoint = run_dir / "checkpoint"
    evaluation_index = validation["run_manifest"]["dense"]
    if (
        validation["split"] != "val"
        or validation["retriever"] != "dense"
        or training["data"]["split"] != "train"
        or not index.get("local_checkpoint")
        or index["model_revision"] != sha256(checkpoint / "model.safetensors")
        or evaluation_index["index_manifest_sha256"]
        != sha256(run_dir / "embeddings.manifest.json")
        or training["data"]["split_manifest_sha256"]
        != validation["run_manifest"]["sha256"]["data/manifests/split_manifest.json"]
    ):
        raise ValueError(f"Inconsistent run artifacts: {run_dir}")

    fingerprint = sha256(run_dir / "dense_val.json")
    existing = mlflow.search_runs(
        experiment_ids=[experiment_id],
        filter_string=f"tags.validation_sha256 = '{fingerprint}' AND status = 'FINISHED'",
        max_results=1,
    )
    if not existing.empty:
        print(f"{run_dir.name}: existing run {existing.iloc[0]['run_id']}")
        return

    params = {
        key: value
        for key, value in training.items()
        if key not in {"data", "step_losses"}
    }
    params.update(
        train_pairs=training["data"]["sampled_pairs"],
        train_pairs_sha256=training["data"]["train_pairs_sha256"],
        split_manifest_sha256=training["data"]["split_manifest_sha256"],
        optimizer_steps=len(training["step_losses"]),
        scored_queries=validation["counts"]["scored"],
        dataset_revision=validation["run_manifest"]["dataset"]["revision"],
        evaluation_git_commit=validation["run_manifest"]["git_commit"],
        chunker_version=index["chunker_version"],
        checkpoint_sha256=index["model_revision"],
        index_manifest_sha256=evaluation_index["index_manifest_sha256"],
    )
    with mlflow.start_run(experiment_id=experiment_id, run_name=run_dir.name) as run:
        mlflow.set_tags({"validation_sha256": fingerprint, "imported_results": "true"})
        mlflow.log_params(params)
        mlflow.log_metrics(
            {
                f"val_{name.replace('@', '_at_')}": value
                for name, value in validation["metrics"].items()
            }
        )
        for step, loss in enumerate(training["step_losses"], start=1):
            mlflow.log_metric("train_loss", loss, step=step)
        for name in REPORT_FILES:
            mlflow.log_artifact(str(run_dir / name))
        mlflow.log_artifacts(str(checkpoint), artifact_path="checkpoint")
    print(f"{run_dir.name}: imported run {run.info.run_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    store = args.store.resolve()
    store.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{store / 'mlflow.db'}")
    client = mlflow.MlflowClient()
    experiment = client.get_experiment_by_name("TechQA TRAIN-001")
    experiment_id = (
        experiment.experiment_id
        if experiment
        else client.create_experiment(
            "TechQA TRAIN-001", artifact_location=(store / "artifacts").as_uri()
        )
    )
    for run_dir in args.runs:
        import_run(run_dir, experiment_id)


if __name__ == "__main__":
    main()
