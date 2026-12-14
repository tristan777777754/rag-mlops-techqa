"""Validate a staged release and its review records before promotion."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from techqa_rag.release.bundle import verify_bundle
from techqa_rag.release.pointer import (
    pointer_lock,
    read_pointer,
    replace_pointer,
    resolve_release,
)


def verify_review(
    manifest_bytes: bytes,
    manifest_sha256: str,
    report_path: Path,
    approval: Path | None,
) -> str:
    manifest = json.loads(manifest_bytes)
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes)
    if manifest["schema_version"] != 1 or manifest["status"] != "staged":
        raise ValueError("Expected a v1 staging manifest")
    if report["schema_version"] != 1 or report["evaluation_split"] != "val":
        raise ValueError("Expected a v1 validation quality report")
    index = manifest["index_bundle"]
    for field, expected in {
        "release_id": manifest["release_id"],
        "model_revision": index["model_revision"],
        "index_version": index["index_version"],
        "index_type": index["index_type"],
        "chunker_version": index["chunker_version"],
        "corpus_sha256": index["chunks_sha256"],
    }.items():
        if report[field] != expected:
            raise ValueError(f"Quality report differs from staged release: {field}")
    if report["model_index_check"] != "PASS" or report["quality_gate"] != "PASS":
        raise ValueError("Quality gate did not pass")
    if approval is None:
        raise ValueError("Explicit approval is required")
    record = json.loads(approval.read_bytes())
    approver = record["approved_by"]
    if (
        record["schema_version"] != 1
        or record["decision"] != "approved"
        or not isinstance(approver, str)
        or not approver.strip()
    ):
        raise ValueError("Expected a v1 approval with an explicit approver")
    if (
        record["release_manifest_sha256"] != manifest_sha256
        or record["quality_report_sha256"] != hashlib.sha256(report_bytes).hexdigest()
    ):
        raise ValueError("Approval differs from the staged manifest or quality report")
    return manifest["release_id"]


def activate(pointer: Path, entry: dict[str, str]) -> None:
    with pointer_lock(pointer):
        previous = read_pointer(pointer)["active"] if pointer.exists() else None
        if previous == entry:
            return
        if previous and previous["release_id"] == entry["release_id"]:
            raise ValueError("Active release ID already refers to another manifest")
        bundle, artifacts, _ = resolve_release(entry)
        verify_bundle(bundle, **artifacts)
        replace_pointer(pointer, entry, previous)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--quality-report", type=Path)
    parser.add_argument("--approval", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--check-only",
        action="store_true",
        help="Verify the manifest and any supplied review records",
    )
    action.add_argument("--activate-pointer", type=Path)
    args = parser.parse_args()

    expected = args.expected_sha256.lower()
    if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
        parser.error("Expected SHA-256 must be 64 hexadecimal characters")

    try:
        manifest_bytes = args.manifest.read_bytes()
    except OSError as exc:
        parser.error(f"Cannot read staging manifest: {exc}")

    actual = hashlib.sha256(manifest_bytes).hexdigest()
    if actual != expected:
        parser.error("Staging manifest checksum mismatch")
    if args.approval and not args.quality_report:
        parser.error("--approval requires --quality-report")
    if args.activate_pointer and not args.quality_report:
        parser.error(
            "--activate-pointer requires --quality-report and explicit approval"
        )
    if args.quality_report:
        try:
            release_id = verify_review(
                manifest_bytes, actual, args.quality_report, args.approval
            )
            if args.activate_pointer:
                pointer = args.activate_pointer.resolve()
                inputs = (args.manifest, args.quality_report, args.approval)
                if any(pointer == path.resolve() for path in inputs):
                    raise ValueError(
                        "Active pointer must be separate from release inputs"
                    )
                activate(
                    pointer,
                    {
                        "release_id": release_id,
                        "manifest_path": str(args.manifest.resolve()),
                        "manifest_sha256": actual,
                    },
                )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.error(str(exc))
        print("Quality gate and explicit approval verified")
        if args.activate_pointer:
            print(f"Active release: {release_id}")
    print(f"Staging manifest checksum verified: {actual}")


if __name__ == "__main__":
    main()
