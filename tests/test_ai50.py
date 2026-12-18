import json

import pytest

from scripts.review_ai50 import decide


def test_manual_decision(tmp_path):
    path = tmp_path / "review.json"
    row = {"source_id": "demo", "hits": [{"chunk_id": "abc", "baseline": "same"}]}
    decide(row, "", "human", "digest", path)
    assert not path.exists()
    with pytest.raises(ValueError):
        decide(row, "0", "human", "digest", path)
    decide(row, "1", "human", "digest", path)
    assert json.loads(path.read_bytes())["chosen_chunk_id"] == "abc"
    with pytest.raises(FileExistsError):
        decide(row, "reject", "human", "digest", path)
    other = tmp_path / "other.json"
    decide(row, "reject", "human", "digest", other)
    assert json.loads(other.read_bytes())["chosen_chunk_id"] is None
