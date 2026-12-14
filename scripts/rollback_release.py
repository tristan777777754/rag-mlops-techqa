"""Restore the previous verified local release."""

import argparse
from pathlib import Path
from time import perf_counter

from techqa_rag.release.bundle import verify_bundle
from techqa_rag.release.pointer import (
    pointer_lock,
    read_pointer,
    replace_pointer,
    resolve_release,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--active-pointer", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    pointer = args.active_pointer.resolve()
    started = perf_counter()
    try:
        with pointer_lock(pointer):
            current = read_pointer(pointer)
            active = current["active"]
            if active["release_id"] == args.release_id:
                print(f"Release already active: {args.release_id}")
                return
            previous = current["previous"]
            if previous is None or previous["release_id"] != args.release_id:
                raise ValueError("Requested release is not the previous Active release")
            bundle, artifacts, _ = resolve_release(previous)
            verify_bundle(bundle, **artifacts)
            replace_pointer(pointer, previous, None)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(f"Restored release {args.release_id} in {perf_counter() - started:.3f}s")


if __name__ == "__main__":
    main()
