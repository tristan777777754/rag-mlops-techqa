"""Validate an index bundle and write a staging release manifest."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from techqa_rag.release.bundle import build_manifest, sha256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--index-bundle", type=Path, required=True)
    parser.add_argument("--embeddings", type=Path, required=True)
    parser.add_argument("--chunks", type=Path, required=True)
    parser.add_argument(
        "--documents", type=Path, default=Path("data/processed/documents.parquet")
    )
    parser.add_argument("--raw-snapshot", type=Path, required=True)
    parser.add_argument("--split-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", args.release_id):
        parser.error(
            "Release ID must be 1 to 128 letters, digits, dots, underscores or hyphens"
        )

    try:
        index_bundle_bytes = args.index_bundle.read_bytes()
        expected = json.loads(index_bundle_bytes)
        if not isinstance(expected, dict):
            raise TypeError("Index bundle manifest must be a JSON object")
        actual = build_manifest(
            args.embeddings, args.chunks, args.raw_snapshot, args.split_manifest
        )
        if expected != actual:
            fields = sorted(
                key
                for key in expected.keys() | actual.keys()
                if key not in expected
                or key not in actual
                or expected[key] != actual[key]
            )
            raise ValueError(
                f"Index bundle differs from artifacts: {', '.join(fields)}"
            )

        release = {
            "schema_version": 1,
            "release_id": args.release_id,
            "status": "staged",
            "index_bundle": actual,
            "index_bundle_sha256": hashlib.sha256(index_bundle_bytes).hexdigest(),
            "artifacts": {
                name: str(getattr(args, name).resolve())
                for name in (
                    "embeddings",
                    "chunks",
                    "documents",
                    "raw_snapshot",
                    "split_manifest",
                )
            },
            "documents_sha256": sha256(args.documents),
        }
        payload = json.dumps(release, indent=2, sort_keys=True) + "\n"
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
        print(f"Staging release manifest SHA-256: {sha256(args.output)}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
