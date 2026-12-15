from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pytest
from fastapi.testclient import TestClient

from techqa_rag.retrieval.bm25 import SearchHit
from techqa_rag.serving import api


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    manifest = Path("reports/index_001/bundle.json")
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")

    hit = SearchHit(chunk_id="chunk-1", doc_id="doc-1", score=0.75)
    monkeypatch.setenv("TECHQA_EMBEDDINGS", "fixture.parquet")
    monkeypatch.setattr(
        api,
        "load_bundle",
        lambda *args, **kwargs: SimpleNamespace(search=lambda question: iter([hit])),
    )

    def read_table(path, *, columns, filters):
        if Path(path).name == "chunks.parquet":
            return pa.table(
                {"chunk_id": ["chunk-1"], "doc_id": ["doc-1"], "text": ["Example text"]}
            )
        assert Path(path).name == "documents.parquet"
        return pa.table({"doc_id": ["doc-1"], "source_filename": ["example.txt"]})

    monkeypatch.setattr(api.pq, "read_table", read_table)
    with TestClient(api.app) as test_client:
        yield test_client


@pytest.mark.parametrize("include_scores", [True, False])
def test_search_returns_source(client, include_scores):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").json() == {"status": "ready"}

    response = client.post(
        "/v1/search",
        json={
            "question": "Example question",
            "top_k": 1,
            "include_scores": include_scores,
        },
    )
    assert response.status_code == 200
    payload = response.json()

    expected = {
        "chunk_id": "chunk-1",
        "doc_id": "doc-1",
        "text": "Example text",
        "source_filename": "example.txt",
    }
    if include_scores:
        expected["score"] = 0.75

    assert payload["query_id"]
    assert payload["release_id"]
    assert payload["results"] == [expected]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"question": "   ", "top_k": 2}, "question"),
        ({"question": "Example question", "top_k": 21}, "top_k"),
    ],
)
def test_search_rejects_invalid_input(client, body, field):
    response = client.post("/v1/search", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


def test_missing_index_keeps_service_live(monkeypatch):
    monkeypatch.setenv("TECHQA_EMBEDDINGS", "missing.parquet")

    def missing_bundle(*args, **kwargs):
        raise FileNotFoundError("missing.parquet")

    monkeypatch.setattr(api, "load_bundle", missing_bundle)
    with TestClient(api.app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert (
            client.post("/v1/search", json={"question": "Example question"}).status_code
            == 503
        )


def test_search_returns_empty_results(client, monkeypatch):
    monkeypatch.setattr(api.app.state.index, "search", lambda question: iter(()))

    response = client.post(
        "/v1/search",
        json={"question": "Example question", "top_k": 2},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["results"] == []
    assert payload["query_id"]
    assert payload["release_id"]


def test_metrics_scope_and_privacy(client, monkeypatch):
    monkeypatch.delenv("TECHQA_METRICS", raising=False)
    assert client.get("/metrics").status_code == 404
    monkeypatch.setenv("TECHQA_METRICS", "1")
    client.get("/health/live")
    client.get("/metrics")
    body = {"question": "private-probe"}
    hit = client.post("/v1/search", json=body).json()
    monkeypatch.setattr(api.app.state.index, "search", lambda question: iter(()))
    assert client.post("/v1/search", json=body).json()["results"] == []
    assert client.post("/v1/search", json={}).status_code == 422
    monkeypatch.setattr(api.app.state, "index", None)
    assert client.post("/v1/search", json=body).status_code == 503
    data = client.get("/metrics").text
    assert 'techqa_requests_total{status_class="2xx"} 2.0' in data
    assert 'techqa_requests_total{status_class="4xx"} 1.0' in data
    assert 'techqa_requests_total{status_class="5xx"} 1.0' in data
    assert "techqa_response_seconds_count 4.0" in data
    assert "techqa_retrieval_seconds_count 2.0" in data
    assert "techqa_empty_total 1.0" in data
    assert hit["release_id"] in data
    for value in (body["question"], hit["query_id"], "Example text", "example.txt"):
        assert value not in data


def test_uncaught_search_error_counted(client, monkeypatch):
    def broken(question):
        raise RuntimeError("broken")

    monkeypatch.setattr(api.app.state.index, "search", broken)
    monkeypatch.setenv("TECHQA_METRICS", "1")
    with pytest.raises(RuntimeError):
        client.post("/v1/search", json={"question": "example"})
    assert (
        'techqa_requests_total{status_class="5xx"} 1.0' in client.get("/metrics").text
    )
