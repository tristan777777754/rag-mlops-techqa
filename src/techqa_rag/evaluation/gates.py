from collections.abc import Mapping


def quality_failures(
    baseline: Mapping[str, float],
    candidate: Mapping[str, float],
    minimum_deltas: Mapping[str, float],
) -> list[str]:
    failures = []
    for metric, minimum_delta in minimum_deltas.items():
        if metric not in baseline or metric not in candidate:
            failures.append(f"{metric}: missing from baseline or candidate")
            continue

        delta = candidate[metric] - baseline[metric]
        if delta < minimum_delta:
            failures.append(
                f"{metric}: delta {delta:+.4f} < required {minimum_delta:+.4f}"
            )

    return failures
