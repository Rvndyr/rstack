import subprocess
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from mc.transcripts import Call
from mc.report import build
from mc.pdf import output_path, render

PRICES = {
    "haiku": {"input": 0.10, "output": 0.50, "cache_write": 0.125, "cache_read": 0.01},
    "sonnet": {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10},
    "opus": {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20},
}


def test_pdf_path_never_overwrites(tmp_path):
    """Create today's file, and output_path returns the -HHMM variant."""
    desktop = tmp_path / "Desktop"
    desktop.mkdir()

    now = datetime.now()
    base_path = desktop / f"model-concierge-report-{now.strftime('%Y-%m-%d')}.pdf"

    # Create the base file
    base_path.write_text("existing")

    # output_path should return a time-suffixed variant
    new_path = output_path(desktop, now)

    assert new_path != base_path
    assert not new_path.exists()
    assert "-" in new_path.stem  # Should have time suffix


def test_render_writes_pdf(tmp_path):
    """A file exists and starts with %PDF, for both populated and empty Report."""
    ts = datetime(2026, 11, 25, tzinfo=timezone.utc)

    # Populated report
    calls = [
        Call("s1", None, "p", ts, "claude-sonnet-5-5", "sonnet", 100_000, 10_000, 5_000, 10_000),
    ]
    report = build(calls, [], [], PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    pdf_path = tmp_path / "test-populated.pdf"
    render(report, pdf_path)

    assert pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF")

    # Empty report
    empty_report = build([], [], [], PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    pdf_path_empty = tmp_path / "test-empty.pdf"
    render(empty_report, pdf_path_empty)

    assert pdf_path_empty.exists()
    assert pdf_path_empty.read_bytes().startswith(b"%PDF")


def test_cli_smoke(tmp_path, monkeypatch):
    """Run mc_report.py with fixtures and check exit 0, stdout, and PDF exists."""
    repo_root = Path(__file__).parent.parent
    mc_report_path = repo_root / "mc_report.py"

    # Set up environment
    fixtures_path = repo_root / "tests" / "fixtures" / "projects"
    env = {
        **os.environ,
        "MC_PROJECTS": str(fixtures_path),
        "MC_HOME": str(tmp_path),
        "MC_ROOT": str(repo_root),
    }

    desktop = tmp_path / "Desktop"
    desktop.mkdir()

    # Run the script
    result = subprocess.run(
        ["uv", "run", str(mc_report_path)],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, f"stderr: {result.stderr}"
    assert "Saved vs all-Opus" in result.stdout or "No data" in result.stdout

    # Check that a PDF was created in Desktop
    pdfs = list(desktop.glob("*.pdf"))
    assert len(pdfs) >= 1


def test_pdf_includes_task_section(tmp_path, monkeypatch):
    import reportlab.rl_config
    from mc.transcripts import Spawn

    monkeypatch.setattr(reportlab.rl_config, "pageCompression", 0)
    ts = datetime(2026, 11, 25, 10, 0, tzinfo=timezone.utc)
    calls = [
        Call("s1", None, "p", ts, "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100),
        Call("s1", "a1", "p", ts + timedelta(minutes=2), "claude-sonnet-5-5", "sonnet", 90_000, 0, 0, 9_000),
        Call("s1", "a2", "p", ts + timedelta(minutes=6), "claude-haiku-5-5", "haiku", 500, 0, 0, 50),
    ]
    spawns = [
        Spawn("s1", "a1", ts + timedelta(minutes=1), "sonnet", "implement API endpoint"),
        Spawn("s1", "a2", ts + timedelta(minutes=5), "haiku", "fix validation bug"),
    ]
    events = [
        {"ts": ts.isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-123", "task": "implement API endpoint", "tier": "sonnet"},
        {"ts": (ts + timedelta(minutes=4)).isoformat(), "event": "route", "session_id": "s1", "ticket": "EAT-124", "task": "fix validation bug", "tier": "haiku"},
    ]
    report = build(calls, spawns, events, PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    pdf_path = tmp_path / "tasks.pdf"
    render(report, pdf_path)

    data = pdf_path.read_bytes()
    assert data.startswith(b"%PDF")
    assert b"Per-Task Breakdown" in data
    assert b"implement API endpoint" in data
    assert b"EAT-124" in data
    assert b"/Subtype /Image" in data  # top-tasks-by-cost chart


def test_pdf_omits_task_section_without_tasks(tmp_path, monkeypatch):
    import reportlab.rl_config

    monkeypatch.setattr(reportlab.rl_config, "pageCompression", 0)
    ts = datetime(2026, 11, 25, tzinfo=timezone.utc)
    calls = [Call("s1", None, "p", ts, "claude-sonnet-5-5", "sonnet", 1000, 0, 0, 100)]
    report = build(calls, [], [], PRICES, since=ts.date(), until=(ts + timedelta(days=1)).date())

    pdf_path = tmp_path / "no-tasks.pdf"
    render(report, pdf_path)

    assert b"Per-Task Breakdown" not in pdf_path.read_bytes()
