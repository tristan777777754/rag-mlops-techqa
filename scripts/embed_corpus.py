import argparse
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import yaml
from sentence_transformers import SentenceTransformer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    config = yaml.safe_load(Path("configs/dense.yaml").read_text(encoding="utf-8"))
    dimension = config["embedding_dim"]
    model = SentenceTransformer(
        config["model_id"], revision=config["revision"], device="cpu"
    )
    if model.max_seq_length != config["max_seq_length"]:
        raise ValueError("Model max sequence length differs from config")

    corpus = pq.ParquetFile("data/processed/chunks.parquet")
    schema = pa.schema([
        ("chunk_id", pa.string()),
        ("doc_id", pa.string()),
        ("embedding", pa.list_(pa.float32(), dimension)),
    ])

    count = 0
    with args.output.open("xb") as output:
        with pq.ParquetWriter(output, schema) as writer:
            for batch in corpus.iter_batches(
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

                writer.write_table(pa.Table.from_arrays([
                    batch.column("chunk_id"),
                    batch.column("doc_id"),
                    pa.FixedSizeListArray.from_arrays(
                        pa.array(vectors.ravel(), type=pa.float32()), dimension
                    ),
                ], schema=schema))
                count += batch.num_rows
                if count == args.limit:
                    break

    print(f"Wrote {count} embeddings to {args.output}")


if __name__ == "__main__":
    main()