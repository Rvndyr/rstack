import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from mc.log import append, read
from mc.paths import log_file


def test_append_and_read_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("MC_ROOT", str(tmp_path))
    monkeypatch.setenv("CLAUDE_SESSION_ID", "sess123")
    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path / "sub")

    event = append("route", ticket="EAT-1", task="fix bug", tier="sonnet", reason="impl task")
    assert event["event"] == "route"
    assert event["session_id"] == "sess123"
    assert "cwd" in event

    events = read()
    assert len(events) == 1
    assert events[0]["ticket"] == "EAT-1"


def test_task_and_reason_capped_at_60(tmp_path, monkeypatch):
    monkeypatch.setenv("MC_ROOT", str(tmp_path))
    long = "x" * 100
    event = append("route", ticket="-", task=long, tier="haiku", reason=long)
    assert len(event["task"]) == 60
    assert len(event["reason"]) == 60


def test_rejects_unknown_event_and_tier(tmp_path, monkeypatch):
    monkeypatch.setenv("MC_ROOT", str(tmp_path))
    try:
        append("badEvent", ticket="-", task="x", tier="haiku")
        assert False, "should raise"
    except ValueError:
        pass

    try:
        append("route", ticket="-", task="x", tier="badTier")
        assert False, "should raise"
    except ValueError:
        pass

    # CLI exit code
    repo_root = Path(__file__).parent.parent
    env = {**os.environ, "MC_ROOT": str(tmp_path), "PYTHONPATH": str(repo_root)}
    result = subprocess.run(
        ["uv", "run", str(repo_root / "bin" / "mc-log"), "badEvent", "-", "task", "haiku"],
        cwd=repo_root,
        env=env,
        capture_output=True,
    )
    assert result.returncode == 2


def test_read_skips_malformed_lines(tmp_path, monkeypatch):
    monkeypatch.setenv("MC_ROOT", str(tmp_path))
    log = log_file()
    log.write_text('{"ts":"2026-11-25T10:00:00Z","event":"route"}\n')
    log.write_text(log.read_text() + "not json\n")
    log.write_text(log.read_text() + '{"ts":"2026-11-25T11:00:00Z","event":"escalate"}\n')

    events = read()
    assert len(events) == 2
