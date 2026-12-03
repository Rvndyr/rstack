import json
import subprocess
from pathlib import Path


def test_hook_silent_for_sonnet(tmp_path, monkeypatch):
    """Hook should output nothing for sonnet-tier prompts."""
    repo_root = Path(__file__).parent.parent
    hook_path = repo_root / "hooks" / "mc-route"

    config = {
        "enabled": True,
        "prompt_hook": True,
        "parent_tier": "sonnet",
        "rules": [
            {"name": "opus", "tier": "opus", "patterns": ["architect"]},
            {"name": "haiku", "tier": "haiku", "patterns": ["git commit"]},
            {"name": "sonnet", "tier": "sonnet", "patterns": ["build"]},
        ],
        "default_tier": "sonnet",
    }

    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))

    hook_input = {
        "tool_name": "UserPromptSubmit",
        "prompt": "build a new feature",
        "session_id": "test123",
    }

    env = {"MC_ROOT": str(tmp_path)}
    result = subprocess.run(
        ["python3", str(hook_path)],
        input=json.dumps(hook_input),
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == ""  # Silent for sonnet


def test_hook_emits_for_haiku(tmp_path):
    """Hook should emit additionalContext for haiku-tier prompts."""
    repo_root = Path(__file__).parent.parent
    hook_path = repo_root / "hooks" / "mc-route"

    config = {
        "enabled": True,
        "prompt_hook": True,
        "parent_tier": "sonnet",
        "rules": [
            {"name": "opus", "tier": "opus", "patterns": ["architect"]},
            {"name": "haiku", "tier": "haiku", "patterns": ["git commit"]},
            {"name": "sonnet", "tier": "sonnet", "patterns": ["build"]},
        ],
        "default_tier": "sonnet",
    }

    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))

    hook_input = {
        "tool_name": "UserPromptSubmit",
        "prompt": "git commit this change",
        "session_id": "test123",
    }

    env = {"MC_ROOT": str(tmp_path)}
    result = subprocess.run(
        ["python3", str(hook_path)],
        input=json.dumps(hook_input),
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0
    output = json.loads(result.stdout)
    assert "hookSpecificOutput" in output
    assert "additionalContext" in output["hookSpecificOutput"]
    assert "haiku" in output["hookSpecificOutput"]["additionalContext"]


def test_hook_silent_when_disabled(tmp_path):
    """Hook should output nothing when enabled=false."""
    repo_root = Path(__file__).parent.parent
    hook_path = repo_root / "hooks" / "mc-route"

    config = {
        "enabled": False,
        "prompt_hook": True,
        "parent_tier": "sonnet",
        "rules": [],
        "default_tier": "sonnet",
    }

    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))

    hook_input = {
        "tool_name": "UserPromptSubmit",
        "prompt": "architect the system",
        "session_id": "test123",
    }

    env = {"MC_ROOT": str(tmp_path)}
    result = subprocess.run(
        ["python3", str(hook_path)],
        input=json.dumps(hook_input),
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == ""  # Silent when disabled
