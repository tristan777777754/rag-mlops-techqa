import argparse
import json
from pathlib import Path

import pyarrow.parquet as pq

from techqa_rag.release.bundle import build_manifest, load_bundle, sha256


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or smoke-test a Parquet bundle")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--embeddings", type=Path, required=True)
    parser.add_argument(
        "--chunks", type=Path, default=Path("data/processed/chunks.parquet")
    )
    parser.add_argument(
        "--raw-snapshot", type=Path, default=Path("data/manifests/raw_snapshot.json")
    )
    parser.add_argument(
        "--split-manifest",
        type=Path,
        default=Path("data/manifests/split_manifest.json"),
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--query", help="Smoke-test query using the cached CPU model")
    args = parser.parse_args()

    artifacts = {
        "embeddings": args.embeddings,
        "chunks": args.chunks,
        "raw_snapshot": args.raw_snapshot,
        "split_manifest": args.split_manifest,
    }
    if args.build:
        manifest = build_manifest(**artifacts)
        with args.manifest.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(manifest, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print(f"Bundle manifest SHA-256: {sha256(args.manifest)}")
        return

    index = load_bundle(args.manifest, local_files_only=True, **artifacts)
    hit = next(index.search(args.query))
    corpus = pq.read_table(
        args.chunks,
        columns=["chunk_id", "doc_id"],
        filters=[("chunk_id", "=", hit.chunk_id)],
    )
    if corpus["doc_id"].to_pylist() != [hit.doc_id]:
        raise ValueError("Top hit does not map to a unique source corpus chunk")
    print(
        json.dumps(
            {
                "manifest_sha256": sha256(args.manifest),
                "device": str(index.model.device),
                "indexed_chunk_count": len(index.chunk_ids),
                "embedding_dim": index.dimension,
                "chunk_id": hit.chunk_id,
                "doc_id": hit.doc_id,
                "score": hit.score,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
