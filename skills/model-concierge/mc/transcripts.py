from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class Call:
    session_id: str
    agent_id: str | None
    project: str
    ts: datetime
    model: str
    family: str
    input: int
    cache_write: int
    cache_read: int
    output: int


@dataclass
class Spawn:
    session_id: str
    agent_id: str
    ts: datetime
    requested_model: str | None
    description: str


def _family(model: str) -> str:
    model_lower = model.lower()
    if "haiku" in model_lower:
        return "haiku"
    elif "sonnet" in model_lower:
        return "sonnet"
    elif "opus" in model_lower:
        return "opus"
    else:
        return "other"


def load(projects_dir: Path, since: datetime, until: datetime) -> tuple[list[Call], list[Spawn], int]:
    calls = []
    spawns = []
    skipped = 0
    seen_messages = {}  # message_id -> Call (keep last)
    agent_tool_uses = []  # Collect Agent tool_use entries

    # Walk all project directories
    for project_dir in projects_dir.iterdir():
        if not project_dir.is_dir():
            continue
        project_name = project_dir.name

        # Find all .jsonl files (parent sessions)
        for jsonl_file in project_dir.glob("*.jsonl"):
            session_id = jsonl_file.stem
            session_dir = project_dir / session_id

            # Load parent session
            skipped += _load_session(jsonl_file, session_id, project_name, None, since, until, seen_messages, agent_tool_uses)

            # Find and match subagent files
            subagents_dir = session_dir / "subagents" if session_dir.is_dir() else None
            if subagents_dir and subagents_dir.is_dir():
                for subagent_file in subagents_dir.glob("agent-*.jsonl"):
                    agent_id = subagent_file.stem.replace("agent-", "")
                    skipped += _load_session(subagent_file, session_id, project_name, agent_id, since, until, seen_messages, None)

                    meta_spawn = _spawn_from_meta(subagent_file, session_id, agent_id)
                    if meta_spawn:
                        if since <= meta_spawn.ts < until:
                            spawns.append(meta_spawn)
                        continue

                    # Match this subagent to an Agent tool_use
                    matching_tool_use = _find_matching_tool_use(agent_tool_uses, session_id, agent_id, subagent_file)
                    if matching_tool_use:
                        spawns.append(Spawn(
                            session_id=session_id,
                            agent_id=agent_id,
                            ts=matching_tool_use["ts"],
                            requested_model=matching_tool_use["requested_model"],
                            description=matching_tool_use["description"],
                        ))

    # Convert seen_messages dict to list
    calls = list(seen_messages.values())
    return calls, spawns, skipped


def _spawn_from_meta(subagent_file: Path, session_id: str, agent_id: str) -> Spawn | None:
    meta_file = subagent_file.with_suffix(".meta.json")
    try:
        meta = json.loads(meta_file.read_text())
        first_entry = json.loads(subagent_file.read_text().splitlines()[0])
        ts = datetime.fromisoformat(first_entry["timestamp"])
    except (OSError, IndexError, json.JSONDecodeError, KeyError, ValueError):
        return None
    return Spawn(
        session_id=session_id,
        agent_id=agent_id,
        ts=ts,
        requested_model=meta.get("model"),
        description=meta.get("description", ""),
    )


def _find_matching_tool_use(agent_tool_uses: list, session_id: str, agent_id: str, subagent_file: Path) -> dict | None:
    # Find the most recent tool_use in the same session that happened before the subagent started
    # Read first line of subagent file to get its start time
    try:
        first_line = subagent_file.read_text().splitlines()[0]
        first_entry = json.loads(first_line)
        subagent_start = datetime.fromisoformat(first_entry["timestamp"])

        # Find matching tool_use
        candidates = [t for t in agent_tool_uses if t["session_id"] == session_id and t["ts"] < subagent_start]
        if candidates:
            return max(candidates, key=lambda t: t["ts"])
    except (IndexError, json.JSONDecodeError, KeyError):
        pass

    return None


def _load_session(
    jsonl_file: Path,
    session_id: str,
    project: str,
    agent_id: str | None,
    since: datetime,
    until: datetime,
    seen_messages: dict,
    agent_tool_uses: list | None,
) -> int:
    skipped = 0
    for line in jsonl_file.read_text().splitlines():
        try:
            entry = json.loads(line)
            ts = datetime.fromisoformat(entry["timestamp"])

            if ts < since or ts >= until:
                continue

            # Parse assistant messages
            if entry.get("type") == "assistant" and "message" in entry:
                msg = entry["message"]
                msg_id = msg.get("id")
                usage = msg.get("usage", {})

                if msg_id:
                    call = Call(
                        session_id=session_id,
                        agent_id=agent_id,
                        project=project,
                        ts=ts,
                        model=msg.get("model", ""),
                        family=_family(msg.get("model", "")),
                        input=usage.get("input_tokens", 0),
                        cache_write=usage.get("cache_creation_input_tokens", 0),
                        cache_read=usage.get("cache_read_input_tokens", 0),
                        output=usage.get("output_tokens", 0),
                    )
                    # Keep last occurrence of each message_id
                    seen_messages[msg_id] = call

            # Parse tool_use for Agent spawns (only from parent sessions)
            elif agent_tool_uses is not None and entry.get("type") == "tool_use" and entry.get("toolName") == "Agent":
                tool_input = entry.get("input", {})
                agent_tool_uses.append({
                    "session_id": session_id,
                    "ts": ts,
                    "requested_model": tool_input.get("model"),
                    "description": tool_input.get("description", ""),
                })

        except (json.JSONDecodeError, KeyError, ValueError):
            skipped += 1
            continue

    return skipped
