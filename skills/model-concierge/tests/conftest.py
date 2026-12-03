import pytest


@pytest.fixture(autouse=True)
def _isolated_metrics_file(tmp_path, monkeypatch):
    # build() appends to metrics history; keep tests from writing into the repo.
    path = tmp_path / "metrics-history.jsonl"
    monkeypatch.setenv("MC_METRICS_FILE", str(path))
    return path
