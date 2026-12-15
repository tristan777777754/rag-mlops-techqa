"""Bounded sequential loopback smoke traffic. Never prints response content."""

import argparse
import json
import time
from collections import Counter
from math import ceil
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def run(port: int, count: int, invalid_every: int) -> None:
    statuses: Counter[int] = Counter()
    durations = []
    empty = 0
    for i in range(1, count + 1):
        invalid = invalid_every > 0 and i % invalid_every == 0
        payload = {
            "question": "Synthetic monitoring probe",
            "top_k": 0 if invalid else 2,
        }
        request = Request(
            f"http://127.0.0.1:{port}/v1/search",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        start = time.perf_counter()
        try:
            with urlopen(request, timeout=20) as response:
                empty += not json.load(response)["results"]
                status = response.status
        except HTTPError as error:
            status = error.code
            error.close()
        durations.append(time.perf_counter() - start)
        statuses[status] += 1
        if status != (422 if invalid else 200):
            raise SystemExit(f"Unexpected HTTP {status} on request {i}")
        time.sleep(0.5)
    durations.sort()
    print(
        json.dumps(
            {
                "statuses": dict(statuses),
                "empty": empty,
                "client_ms": {
                    f"p{q}": round(durations[ceil(count * q / 100) - 1] * 1000, 2)
                    for q in (50, 95)
                },
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--invalid-every", type=int, default=0)
    args = parser.parse_args()
    if not 1 <= args.count <= 300 or args.invalid_every < 0:
        parser.error("count must be 1..300 and invalid-every nonnegative")
    run(args.port, args.count, args.invalid_every)
