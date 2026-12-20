import logging
import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from itertools import islice
from pathlib import Path
from secrets import compare_digest
from typing import Annotated
from uuid import UUID, uuid4

import pyarrow.parquet as pq
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from techqa_rag.feedback import Store, load_pool
from techqa_rag.release.bundle import load_bundle, sha256
from techqa_rag.release.pointer import read_pointer, resolve_release
from techqa_rag.serving.metrics import SearchMetrics

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.index = None
    app.state.feedback = None
    app.state.metrics = SearchMetrics()

    try:
        pointer = os.environ.get("TECHQA_ACTIVE_POINTER")
        if pointer is not None:
            entry = read_pointer(Path(pointer))["active"]
            manifest, artifacts, documents = resolve_release(entry)
            release_id = entry["release_id"]
        else:
            manifest = Path("reports/index_001/bundle.json")
            artifacts = {
                "embeddings": Path(os.environ["TECHQA_EMBEDDINGS"]),
                "chunks": Path("data/processed/chunks.parquet"),
                "raw_snapshot": Path("data/manifests/raw_snapshot.json"),
                "split_manifest": Path("data/manifests/split_manifest.json"),
            }
            documents = Path("data/processed/documents.parquet")
            release_id = sha256(manifest)
        index = load_bundle(manifest, local_files_only=True, **artifacts)
        app.state.chunks = artifacts["chunks"]
        app.state.documents = documents
        app.state.release_id = release_id
        app.state.versions = (
            {
                "model_revision": manifest["model_revision"],
                "index_version": manifest["index_version"],
            }
            if isinstance(manifest, dict)
            else {}
        )
        app.state.index = index
        app.state.metrics.release.labels(release_id).set(1)
    except Exception:
        logger.exception("Failed to load the RET-002 retrieval bundle")

    if (db := os.getenv("TECHQA_FEEDBACK_DB")) and app.state.index is not None:
        token = os.getenv("TECHQA_FEEDBACK_TOKEN", "")
        if pointer is not None or len(token) < 32 or not token.isascii():
            raise RuntimeError(
                "Feedback requires INDEX-001 and a 32+ character ASCII token"
            )
        app.state.feedback = Store(Path(db), release_id, load_pool())
    yield


app = FastAPI(title="TechQA Retrieval API", lifespan=lifespan)


@app.middleware("http")
async def measure_search(request: Request, call_next):
    if request.method != "POST" or request.url.path != "/v1/search":
        return await call_next(request)
    metrics = request.app.state.metrics
    outcome = "5xx"
    with metrics.duration.time():
        try:
            response = await call_next(request)
            outcome = f"{response.status_code // 100}xx"
            if outcome == "2xx" and request.state.empty:
                metrics.empty.inc()
            return response
        finally:
            metrics.requests.labels(outcome).inc()


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    if os.getenv("TECHQA_METRICS") != "1":
        raise HTTPException(status_code=404)
    return request.app.state.metrics.render()


@app.get("/health/live")
def health_live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready(request: Request) -> JSONResponse:
    if request.app.state.index is None:
        return JSONResponse({"status": "not_ready"}, status_code=503)

    return JSONResponse({"status": "ready"})


class SearchRequest(BaseModel):
    feedback_consent: StrictBool = False
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    include_scores: bool = True

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


def authorized_store(request: Request) -> Store:
    store = request.app.state.feedback
    if store is None:
        raise HTTPException(404, "Feedback disabled")
    expected = "Bearer " + os.environ["TECHQA_FEEDBACK_TOKEN"]
    if not compare_digest(
        request.headers.get("authorization", "").encode(), expected.encode()
    ):
        raise HTTPException(401, "Bearer token required")
    return store


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query_id: UUID
    rating: int = Field(strict=True, ge=1, le=5)
    chosen_relevant_chunk_ids: list[
        Annotated[str, Field(min_length=1, max_length=256)]
    ] = Field(max_length=20)


@app.post("/v1/feedback", status_code=201)
def feedback(
    body: FeedbackRequest, store: Annotated[Store, Depends(authorized_store)]
) -> dict[str, str]:
    try:
        fid = store.submit(
            str(body.query_id), body.rating, body.chosen_relevant_chunk_ids
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Feedback already submitted") from exc
    return {"feedback_id": fid, "review_status": "pending"}


@app.post("/v1/search")
def search(body: SearchRequest, request: Request):
    index = request.app.state.index
    if index is None:
        raise HTTPException(status_code=503, detail="Search index is not ready")

    store = authorized_store(request) if body.feedback_consent else None
    if store and body.question not in store.sources:
        raise HTTPException(422, "Use an eligible training question for feedback")

    with request.app.state.metrics.retrieval.time():
        hits = list(islice(index.search(body.question), body.top_k))
    request.state.empty = not hits
    results = []

    if hits:
        chunks = pq.read_table(
            request.app.state.chunks,
            columns=["chunk_id", "doc_id", "text"],
            filters=[("chunk_id", "in", [hit.chunk_id for hit in hits])],
        ).to_pylist()
        documents = pq.read_table(
            request.app.state.documents,
            columns=["doc_id", "source_filename"],
            filters=[("doc_id", "in", list({hit.doc_id for hit in hits}))],
        ).to_pylist()

        chunks_by_id = {row["chunk_id"]: row for row in chunks}
        filenames = {row["doc_id"]: row["source_filename"] for row in documents}

        for hit in hits:
            chunk = chunks_by_id.get(hit.chunk_id)
            filename = filenames.get(hit.doc_id)
            if chunk is None or chunk["doc_id"] != hit.doc_id or filename is None:
                raise HTTPException(
                    status_code=503, detail="Source metadata unavailable"
                )

            result = {
                "chunk_id": hit.chunk_id,
                "doc_id": hit.doc_id,
                "text": chunk["text"],
                "source_filename": filename,
            }
            if body.include_scores:
                result["score"] = hit.score
            results.append(result)

    query_id = str(uuid4())
    trace = {}
    if store:
        trace["trace_id"] = store.record(
            query_id, body.question, [r["chunk_id"] for r in results]
        )
    return {
        "query_id": query_id,
        **trace,
        "release_id": request.app.state.release_id,
        **request.app.state.versions,
        "results": results,
    }
