"""Run the TRAIN-001 MiniLM smoke test on CPU."""

import argparse
import json
from hashlib import file_digest
from pathlib import Path

import pandas as pd
import torch
import yaml
from sentence_transformers import SentenceTransformer
from torch.nn import functional as F


def train_step(model, batch, optimizer):
    doc_ids = batch["positive_doc_id"].tolist()
    same_doc = torch.tensor([[left == right for right in doc_ids] for left in doc_ids])
    if same_doc.all():
        return None

    queries = model(model.tokenize(batch["query"].tolist()))["sentence_embedding"]
    positives = model(model.tokenize(batch["positive_text"].tolist()))[
        "sentence_embedding"
    ]
    logits = 20 * (F.normalize(queries) @ F.normalize(positives).T)
    targets = torch.arange(len(batch))
    diagonal = torch.eye(len(batch), dtype=torch.bool)
    logits = logits.masked_fill(same_doc & ~diagonal, float("-inf"))
    loss = F.cross_entropy(logits, targets)
    if not torch.isfinite(loss):
        raise RuntimeError("Training loss is not finite")

    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    return loss.item()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    metadata = json.loads(
        args.pairs.with_name("metadata.json").read_text(encoding="utf-8")
    )
    with args.pairs.open("rb") as stream:
        fingerprint = file_digest(stream, "sha256").hexdigest()
    if metadata["split"] != "train" or metadata["train_pairs_sha256"] != fingerprint:
        raise ValueError("Expected a train-only Parquet matching metadata.json")

    pairs = pd.read_parquet(args.pairs)
    if len(pairs) != metadata["sampled_pairs"] or not pairs["query_id"].is_unique:
        raise ValueError("Expected one pair per sampled query")
    if args.output.exists():
        raise FileExistsError(f"Output already exists: {args.output}")

    config = yaml.safe_load(Path("configs/dense.yaml").read_text(encoding="utf-8"))
    seed = 42
    batch_size = 4
    learning_rate = 2e-5
    torch.manual_seed(seed)
    model = SentenceTransformer(
        config["model_id"], revision=config["revision"], device="cpu"
    )
    model.max_seq_length = config["max_seq_length"]
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    pairs = pairs.sample(frac=1, random_state=seed).reset_index(drop=True)

    losses = []
    for start in range(0, len(pairs), batch_size):
        loss = train_step(model, pairs.iloc[start : start + batch_size], optimizer)
        if loss is not None:
            losses.append(loss)
            print(f"step {len(losses):02d}  loss={loss:.4f}", flush=True)
    if not losses:
        raise RuntimeError("No batch contained usable negatives")

    args.output.mkdir(parents=True, exist_ok=False)
    checkpoint = args.output / "checkpoint"
    model.save_pretrained(str(checkpoint))
    reloaded = SentenceTransformer(str(checkpoint), device="cpu")
    vector = reloaded.encode(["checkpoint reload test"], convert_to_tensor=True)
    if vector.shape != (1, config["embedding_dim"]) or not torch.isfinite(vector).all():
        raise RuntimeError("Checkpoint reload produced an invalid embedding")

    run_metadata = {
        "base_model": config["model_id"],
        "base_revision": config["revision"],
        "device": "cpu",
        "torch_version": str(torch.__version__),
        "seed": seed,
        "epochs": 1,
        "batch_size": batch_size,
        "learning_rate": learning_rate,
        "max_length": config["max_seq_length"],
        "similarity_scale": 20,
        "data": metadata,
        "step_losses": losses,
    }
    report = args.output / "smoke_run.json"
    report.write_text(json.dumps(run_metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Optimizer steps: {len(losses)}")
    print(f"Checkpoint reloaded successfully: {checkpoint}")
    print(f"Run metadata: {report}")


if __name__ == "__main__":
    main()
