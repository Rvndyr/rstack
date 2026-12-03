import os
from pathlib import Path


def root() -> Path:
    return Path(os.environ.get("MC_ROOT") or Path(__file__).resolve().parent.parent)


def home() -> Path:
    return Path(os.environ.get("MC_HOME") or Path.home())


def projects() -> Path:
    return Path(os.environ.get("MC_PROJECTS") or home() / ".claude" / "projects")


def log_file() -> Path:
    return root() / "mc-log.jsonl"


def metrics_file() -> Path:
    return Path(os.environ.get("MC_METRICS_FILE") or root() / "metrics-history.jsonl")
