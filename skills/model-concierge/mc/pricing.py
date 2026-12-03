from __future__ import annotations

from mc.transcripts import Call, Spawn


def cost(call: Call, prices: dict, family: str | None = None) -> float | None:
    """Calculate cost of a call. Returns None if family not in prices."""
    target_family = family or call.family

    if target_family not in prices:
        return None

    family_prices = prices[target_family]

    # Cost per million tokens, convert to actual tokens
    total = (
        call.input * family_prices["input"] / 1_000_000 +
        call.cache_write * family_prices["cache_write"] / 1_000_000 +
        call.cache_read * family_prices["cache_read"] / 1_000_000 +
        call.output * family_prices["output"] / 1_000_000
    )

    return total


def opus_baseline(call: Call, prices: dict) -> float | None:
    """Calculate what this call would have cost on Opus."""
    return cost(call, prices, family="opus")


def single_session_extra_tokens(calls: list[Call], spawns: list[Spawn]) -> int:
    """
    Estimate extra tokens if all work was in one session.

    For each subagent call, add the parent's context size (input + cache_read + cache_write)
    from the last parent call before that agent's spawn.
    """
    extra = 0

    # Build spawn lookup by agent_id
    spawn_by_agent = {s.agent_id: s for s in spawns}

    # Find subagent calls
    for call in calls:
        if call.agent_id is None:
            continue  # Skip parent calls

        spawn = spawn_by_agent.get(call.agent_id)
        if not spawn:
            continue  # No matching spawn found

        # Find the last parent call before this spawn
        parent_context = 0
        for parent_call in calls:
            if parent_call.agent_id is not None:
                continue  # Skip other subagent calls
            if parent_call.ts >= spawn.ts:
                continue  # Must be before the spawn

            # This is a parent call before the spawn - calculate its context
            parent_context = (
                parent_call.input +
                parent_call.cache_write +
                parent_call.cache_read
            )

        extra += parent_context

    return extra


def single_session_extra_cost(calls: list[Call], spawns: list[Spawn], prices: dict) -> float:
    """
    Calculate the cost of extra tokens in single-session baseline.

    Prices those tokens as cache_read at the parent's family.
    """
    extra_tokens = single_session_extra_tokens(calls, spawns)

    # Find the parent's family from the first parent call
    parent_family = "sonnet"  # default
    for call in calls:
        if call.agent_id is None:
            parent_family = call.family
            break

    if parent_family not in prices:
        return 0.0

    cache_read_price = prices[parent_family]["cache_read"]
    return extra_tokens * cache_read_price / 1_000_000
