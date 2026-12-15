from fastapi import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)


class SearchMetrics:
    """One registry per API lifespan, for the single-worker deployment."""

    def __init__(self) -> None:
        registry = self.registry = CollectorRegistry()
        self.requests = Counter(
            "techqa_requests", "Search attempts", ["status_class"], registry=registry
        )
        for status in ("2xx", "4xx", "5xx"):
            self.requests.labels(status)
        self.empty = Counter(
            "techqa_empty", "Empty successful searches", registry=registry
        )
        self.duration = Histogram(
            "techqa_response_seconds",
            "Search time to response headers",
            registry=registry,
        )
        self.retrieval = Histogram(
            "techqa_retrieval_seconds",
            "Index search including iteration",
            registry=registry,
        )
        self.release = Gauge(
            "techqa_release_info", "Loaded bundle", ["release_id"], registry=registry
        )

    def render(self) -> Response:
        return Response(generate_latest(self.registry), media_type=CONTENT_TYPE_LATEST)
