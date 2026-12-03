import json
import subprocess
from pathlib import Path


def test_install_idempotent(tmp_path):
    """Install script should be idempotent - run twice without error."""
    repo_root = Path(__file__).parent.parent
    install_script = repo_root / "install.sh"

    mc_home = tmp_path / "home"
    mc_home.mkdir()

    claude_dir = mc_home / ".claude"
    claude_dir.mkdir()

    # Create settings.json
    settings = claude_dir / "settings.json"
    settings.write_text(json.dumps({"model": "sonnet", "hooks": {}}))

    env = {"MC_HOME": str(mc_home), "HOME": str(mc_home)}

    # Run first time
    result1 = subprocess.run(
        ["bash", str(install_script)],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result1.returncode == 0, f"First run failed: {result1.stderr}"

    # Check symlinks exist
    skills_dir = mc_home / ".claude" / "skills"
    agents_dir = mc_home / ".claude" / "agents"

    assert (skills_dir / "model-concierge").is_symlink()
    assert (skills_dir / "mc-report").is_symlink()
    assert (agents_dir / "mc-haiku.md").is_symlink()
    assert (agents_dir / "mc-sonnet.md").is_symlink()
    assert (agents_dir / "mc-opus.md").is_symlink()

    # Settings should be unchanged (no --with-hook flag)
    settings_data = json.loads(settings.read_text())
    assert "UserPromptSubmit" not in settings_data.get("hooks", {})

    # Run second time - should not error
    result2 = subprocess.run(
        ["bash", str(install_script)],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
    )

    assert result2.returncode == 0, f"Second run failed: {result2.stderr}"

    # Symlinks should still exist
    assert (skills_dir / "model-concierge").is_symlink()
    assert (skills_dir / "mc-report").is_symlink()
