import json
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).parent.parent


def _env(tmp_path):
    (tmp_path / "Desktop").mkdir(exist_ok=True)
    return {
        **os.environ,
        "MC_PROJECTS": str(REPO / "tests" / "fixtures" / "projects"),
        "MC_HOME": str(tmp_path),
        "MC_ROOT": str(REPO),
    }


def _run(script, *args, env):
    return subprocess.run(["uv", "run", str(REPO / script), *args], cwd=REPO, env=env, capture_output=True, text=True)


def test_mc_report_by_task(tmp_path):
    result = _run("mc_report.py", "--since", "2026-01-01", "--until", "2026-12-31", "--by-task", env=_env(tmp_path))

    assert result.returncode == 0, result.stderr
    assert "Per-Task Breakdown" in result.stdout


def test_mc_report_json_export_and_history(tmp_path, _isolated_metrics_file):
    out = tmp_path / "tasks.json"
    result = _run("mc_report.py", "--since", "2026-01-01", "--until", "2026-12-31", "--json", str(out), env=_env(tmp_path))

    assert result.returncode == 0, result.stderr
    data = json.loads(out.read_text())
    assert {"task_breakdowns", "by_task", "task_by_ticket", "by_tier", "cost_actual"} <= set(data)
    assert str(out) in result.stdout


def test_mc_trends_cli(tmp_path, _isolated_metrics_file):
    from datetime import datetime, timedelta, timezone
    from mc import metrics_db
    from mc.metrics_db import MetricEvent

    now = datetime.now(timezone.utc)
    metrics_db.append([
        MetricEvent(now - timedelta(days=d), "EAT-123", "implement API endpoint", "sonnet", "s1", f"a{d}",
                    1000, 0, 0, 100, 1100, 1.5, {"sonnet": 1.5})
        for d in (1, 9)
    ])
    env = _env(tmp_path)

    result = _run("mc_trends.py", "--task", "implement", "--last", "30d", env=env)
    assert result.returncode == 0, result.stderr
    assert "implement" in result.stdout
    assert "last 30 days" in result.stdout
    assert "Week-over-week" in result.stdout

    by_ticket = _run("mc_trends.py", "--ticket", "EAT-123", env=env)
    assert by_ticket.returncode == 0, by_ticket.stderr
    assert "EAT-123" in by_ticket.stdout

    none = _run("mc_trends.py", "--tier", "haiku", "--last", "7d", env=env)
    assert none.returncode == 0, none.stderr
    assert "No executions" in none.stdout


def test_mc_trends_rejects_bad_window(tmp_path):
    result = _run("mc_trends.py", "--last", "soon", env=_env(tmp_path))
    assert result.returncode != 0
