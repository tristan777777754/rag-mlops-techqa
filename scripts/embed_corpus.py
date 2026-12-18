import argparse
import json
from hashlib import file_digest
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import yaml
from sentence_transformers import SentenceTransformer


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--cuda", action="store_true")
    parser.add_argument("--checkpoint", type=Path, help="Local TRAIN-001 checkpoint")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    config = yaml.safe_load(Path("configs/dense.yaml").read_text(encoding="utf-8"))
    dimension = config["embedding_dim"]
    model_id = config["model_id"]
    model_revision = config["revision"]
    if args.checkpoint is not None:
        checkpoint = args.checkpoint.resolve()
        model_id = str(checkpoint)
        model_revision = sha256(checkpoint / "model.safetensors")
    model = SentenceTransformer(
        model_id,
        revision=config["revision"] if args.checkpoint is None else None,
        device="cuda" if args.cuda else "cpu",
    )
    if model.max_seq_length != config["max_seq_length"]:
        raise ValueError("Model max sequence length differs from config")

    chunks_path = Path("data/processed/chunks.parquet")
    parquet = pq.ParquetFile(chunks_path)
    versions = parquet.read(columns=["chunker_version"]).column(0)
    (chunker_version,) = versions.unique().to_pylist()

    schema = pa.schema(
        [
            ("chunk_id", pa.string()),
            ("doc_id", pa.string()),
            ("embedding", pa.list_(pa.float32(), dimension)),
        ]
    )

    count = 0
    with args.output.open("xb") as output, pq.ParquetWriter(output, schema) as writer:
        for batch in parquet.iter_batches(
            batch_size=32, columns=["chunk_id", "doc_id", "text"]
        ):
            if args.limit is not None:
                batch = batch.slice(0, args.limit - count)

            vectors = model.encode(
                batch.column("text").to_pylist(),
                batch_size=32,
                normalize_embeddings=True,
            )
            if vectors.shape != (batch.num_rows, dimension):
                raise ValueError(f"Unexpected embedding shape: {vectors.shape}")
            if not np.isfinite(vectors).all():
                raise ValueError("Embedding batch contains non-finite values")

            writer.write_table(
                pa.Table.from_arrays(
                    [
                        batch.column("chunk_id"),
                        batch.column("doc_id"),
                        pa.FixedSizeListArray.from_arrays(
                            pa.array(vectors.ravel(), type=pa.float32()), dimension
                        ),
                    ],
                    schema=schema,
                )
            )
            count += batch.num_rows
            if count % 8192 == 0:
                print(f"Indexed {count}/{parquet.metadata.num_rows}", flush=True)
            if count == args.limit:
                break
    embedding_sha256 = sha256(args.output)
    manifest = {
        "schema_version": 1,
        "index_version": embedding_sha256,
        "model_id": model_id,
        "model_revision": model_revision,
        "embedding_dim": config["embedding_dim"],
        "max_seq_length": config["max_seq_length"],
        "normalized_embeddings": True,
        "chunker_version": chunker_version,
        "chunks_sha256": sha256(chunks_path),
        "embeddings_sha256": embedding_sha256,
        "indexed_chunk_count": count,
        "corpus_chunk_count": parquet.metadata.num_rows,
        "requested_limit": args.limit,
    }
    if args.checkpoint is not None:
        manifest["local_checkpoint"] = True
    if args.cuda:
        import torch

        manifest["encoder_runtime"] = {
            "gpu": torch.cuda.get_device_name(),
            "cuda": torch.version.cuda,
            "torch": str(torch.__version__),
            "batch_size": 32,
            "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
            "peak_reserved_bytes": torch.cuda.max_memory_reserved(),
        }
    manifest_path = args.output.with_suffix(".manifest.json")

    with manifest_path.open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)
        stream.write("\n")

    print(f"Wrote {count} embeddings to {args.output}")


if __name__ == "__main__":
    main()
