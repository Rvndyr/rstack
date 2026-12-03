from __future__ import annotations

import json
from pathlib import Path
from mc.paths import root


def load(path: Path | None = None) -> dict:
    if path is None:
        path = root() / "config.json"
    return json.loads(path.read_text())
