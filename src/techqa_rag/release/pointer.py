"""Resolve the exact local artifacts selected by an Active pointer."""

import hashlib
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from techqa_rag.release.bundle import sha256

INDEX_ARTIFACTS = ("embeddings", "chunks", "raw_snapshot", "split_manifest")


def read_pointer(path: Path) -> dict:
    pointer = json.loads(path.read_bytes())
    if pointer["schema_version"] != 1:
        raise ValueError("Unsupported Active pointer schema version")
    return pointer


@contextmanager
def pointer_lock(pointer: Path) -> Iterator[None]:
    lock = pointer.with_name(f"{pointer.name}.lock")
    with lock.open("x"):
        pass
    try:
        yield
    finally:
        lock.unlink()


def replace_pointer(pointer: Path, active: dict, previous: dict | None) -> None:
    payload = (
        json.dumps(
            {"schema_version": 1, "active": active, "previous": previous},
            indent=2,
            sort_keys=True,
        ).encode()
        + b"\n"
    )
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=pointer.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(pointer)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def resolve_release(entry: dict) -> tuple[dict, dict[str, Path], Path]:
    payload = Path(entry["manifest_path"]).read_bytes()
    if hashlib.sha256(payload).hexdigest() != entry["manifest_sha256"]:
        raise ValueError("Release manifest checksum mismatch")
    manifest = json.loads(payload)
    if (
        manifest["schema_version"] != 1
        or manifest["status"] != "staged"
        or manifest["release_id"] != entry["release_id"]
    ):
        raise ValueError("Release manifest does not match pointer")
    paths = manifest["artifacts"]
    artifacts = {name: Path(paths[name]) for name in INDEX_ARTIFACTS}
    documents = Path(paths["documents"])
    if sha256(documents) != manifest["documents_sha256"]:
        raise ValueError("Documents checksum differs from release manifest")
    return manifest["index_bundle"], artifacts, documents
