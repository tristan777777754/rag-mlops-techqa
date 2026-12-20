"""Local MLflow sink for the CT CLI, using the separate TRAIN-001 environment."""

import json
import sys
from hashlib import file_digest
from pathlib import Path

NAME = "TechQA CT-001"
REGISTRY = "techqa-ct-candidates"


def fingerprint(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def eligible(info: dict, gate: dict, index: dict) -> bool:
    return (
        info["mode"] == "full"
        and gate["status"] == "PASS"
        and gate["split"] == "val"
        and gate["counts"]["scored"] > 0
        and index["requested_limit"] is None
        and index["indexed_chunk_count"]
        == index["corpus_chunk_count"]
        == info["bundle"]["indexed_chunk_count"]
    )


def track(root: Path, store: Path) -> None:
    import mlflow

    store.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{store / 'mlflow.db'}")
    mlflow.set_registry_uri(mlflow.get_tracking_uri())
    client = mlflow.MlflowClient()
    exp = client.get_experiment_by_name(NAME)
    eid = (
        exp.experiment_id
        if exp
        else client.create_experiment(
            NAME, artifact_location=(store / "artifacts").as_uri()
        )
    )

    def read(name):
        return json.loads((root / name).read_bytes())

    info, gate, index, train = map(
        read,
        (
            "pipeline.json",
            "gate.json",
            "embeddings.manifest.json",
            "model/smoke_run.json",
        ),
    )
    key = "dataset_v3" if "dataset_v3" in info else "dataset_v2"
    with mlflow.start_run(experiment_id=eid, run_name=root.name) as run:
        rid = run.info.run_id
        mlflow.set_tags(
            {
                "quality_gate": gate["status"],
                "mode": info["mode"],
                "commit": info["commit"],
            }
        )
        mlflow.log_params(
            {
                **{k: v for k, v in train.items() if k not in ("step_losses", "data")},
                **{
                    k: v
                    for k, v in info["pairs"].items()
                    if k not in ("overlay", "bundle", "sources", "audit")
                },
                key: info[key],
                "index_version": index["index_version"],
                "chunker_version": index["chunker_version"],
                "loss": "masked in-batch cross entropy",
            }
        )
        for i, value in enumerate(train["step_losses"], 1):
            mlflow.log_metric("train_loss", value, step=i)
        mlflow.log_metrics(
            {k.replace("@", "_at_"): v for k, v in gate.get("metrics", {}).items()}
        )
        for name in (
            "pipeline.json",
            "gate.json",
            f"feedback_{key}.dvc",
            "model/smoke_run.json",
        ):
            mlflow.log_artifact(str(root / name))
        if (root / "validation.json").exists():
            mlflow.log_artifact(str(root / "validation.json"))
        mlflow.log_artifact(
            str(root / "embeddings.manifest.json"), artifact_path="bundle"
        )
        version = None
        if eligible(info, gate, index):
            validation = read("validation.json")
            if (
                validation["split"] != "val"
                or validation["metrics"] != gate["metrics"]
                or validation["counts"] != gate["counts"]
                or validation["run_manifest"]["dense"]["index_manifest"] != index
                or fingerprint(root / "validation.json") != gate["validation_sha256"]
                or fingerprint(root / "model/checkpoint/model.safetensors")
                != index["model_revision"]
                or fingerprint(root / "embeddings.parquet")
                != index["embeddings_sha256"]
            ):
                raise ValueError("Candidate artifacts differ from validation")
            mlflow.log_artifacts(
                str(root / "model/checkpoint"), artifact_path="bundle/checkpoint"
            )
            mlflow.log_artifact(
                str(root / "embeddings.parquet"), artifact_path="bundle"
            )
            if not client.search_registered_models(
                filter_string=f"name = '{REGISTRY}'"
            ):
                client.create_registered_model(REGISTRY)
            model = client.create_model_version(
                REGISTRY,
                source=mlflow.get_artifact_uri("bundle"),
                run_id=rid,
                tags={"status": "candidate", "index_version": index["index_version"]},
            )
            version = model.version
        result = {
            "run_id": rid,
            "experiment_id": eid,
            "candidate_version": version,
            "gate": gate["status"],
        }
        (root / "tracking.json").write_text(json.dumps(result, indent=2) + "\n")
        print(result)


if __name__ == "__main__":
    track(Path(sys.argv[1]), Path.home() / "techqa-mlflow/tracking")
