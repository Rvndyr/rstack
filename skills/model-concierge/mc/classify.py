import re


def classify(text: str, config: dict) -> tuple[str, str]:
    text = text.strip()

    # Check override prefixes
    first_token = text.split()[0] if text else ""
    overrides = config.get("override_prefixes", {})
    if first_token in overrides:
        return (overrides[first_token], "override")

    # Check rules in order
    for rule in config.get("rules", []):
        tier = rule["tier"]
        patterns = rule["patterns"]
        for pattern in patterns:
            # Build regex: \b + escaped pattern with spaces as \s+ + \b
            escaped = re.escape(pattern).replace(r"\ ", r"\s+")
            regex = rf"\b{escaped}\b"
            if re.search(regex, text, re.IGNORECASE):
                return (tier, rule["name"])

    # Default
    default_tier = config.get("default_tier", "sonnet")
    return (default_tier, "default")
