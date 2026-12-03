import json
from pathlib import Path
from mc.config import load
from mc.classify import classify

FAKE_CONFIG = {
    "version": 1,
    "enabled": True,
    "rules": [
        {"name": "opus", "tier": "opus", "patterns": ["architect", "evaluate", "redesign"]},
        {"name": "haiku", "tier": "haiku", "patterns": ["git commit", "git push", "add import", "format"]},
        {"name": "sonnet", "tier": "sonnet", "patterns": ["build", "implement", "add feature"]},
    ],
    "default_tier": "sonnet",
    "override_prefixes": {"!haiku": "haiku", "!sonnet": "sonnet", "!opus": "opus"},
}


def test_opus_wins_over_sonnet():
    tier, rule = classify("redesign the build pipeline", FAKE_CONFIG)
    assert tier == "opus" and rule == "opus"


def test_haiku_phrase():
    tier, rule = classify("add import for Path", FAKE_CONFIG)
    assert tier == "haiku" and rule == "haiku"


def test_sonnet_phrase():
    tier, rule = classify("add feature flags", FAKE_CONFIG)
    assert tier == "sonnet" and rule == "sonnet"


def test_default():
    tier, rule = classify("hello there", FAKE_CONFIG)
    assert tier == "sonnet" and rule == "default"


def test_case_insensitive():
    tier, rule = classify("GIT PUSH now", FAKE_CONFIG)
    assert tier == "haiku"


def test_no_substring_matches():
    tier, rule = classify("show the latest formatted output", FAKE_CONFIG)
    assert tier == "sonnet" and rule == "default"


def test_override_prefix():
    tier, rule = classify("!opus rename x", FAKE_CONFIG)
    assert tier == "opus" and rule == "override"
