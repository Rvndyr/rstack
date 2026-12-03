import json
import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "remove_matchmaker.sh"
MM_FILES = ["cc-config.json", "cc-effort-advisor.sh", "cc-launch.sh", "mm-control.sh", ".mm-kill"]


def make_home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    hooks = home / ".claude" / "hooks"
    (hooks / "sonar-secrets").mkdir(parents=True)
    (hooks / "sonar-secrets" / "x").write_text("keep")
    for name in MM_FILES:
        (hooks / name).write_text(name)
    settings = {
        "model": "sonnet",
        "hooks": {
            "PreToolUse": [
                {"matcher": "Agent", "hooks": [{"type": "command", "command": "bash ~/.claude/hooks/cc-effort-advisor.sh"}]},
                {"matcher": "Bash", "hooks": [{"type": "command", "command": "other-hook"}]},
            ]
        },
    }
    (home / ".claude" / "settings.json").write_text(json.dumps(settings))
    (home / ".bashrc").write_text(
        "export FOO=1\nalias cc='~/.claude/hooks/cc-launch.sh'\nsource ~/.claude/hooks/mm-control.sh\n"
    )
    return home


def run(home: Path, root: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "MC_HOME": str(home), "MC_ROOT": str(root)}
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True)


def snapshot(home: Path) -> dict:
    return {str(p.relative_to(home)): p.read_text() for p in home.rglob("*") if p.is_file()}


def test_removes_and_backs_up(tmp_path):
    home = make_home(tmp_path)
    root = tmp_path / "root"
    result = run(home, root)
    assert result.returncode == 0, result.stderr

    hooks = home / ".claude" / "hooks"
    for name in MM_FILES:
        assert not (hooks / name).exists()
    assert (hooks / "sonar-secrets" / "x").read_text() == "keep"

    backup = root / "matchmaker-backup"
    for name in MM_FILES + ["settings.json", ".bashrc"]:
        assert (backup / name).exists(), name

    settings = json.loads((home / ".claude" / "settings.json").read_text())
    commands = [h["command"] for e in settings["hooks"]["PreToolUse"] for h in e["hooks"]]
    assert commands == ["other-hook"]
    assert settings["model"] == "sonnet"

    bashrc = (home / ".bashrc").read_text()
    assert "export FOO=1" in bashrc
    assert "cc-launch" not in bashrc and "mm-control" not in bashrc

    before = snapshot(home)
    again = run(home, root)
    assert again.returncode == 0, again.stderr
    assert snapshot(home) == before
