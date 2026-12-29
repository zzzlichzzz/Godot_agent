"""Read the optional architecture map for both planning and confirmation."""
import json

from .domain import arch


def read_map(fs, prefix, policy):
    rel = prefix + "docs/architecture_map.json"
    try:
        raw = None if policy.deny_reason(rel) else json.loads(
            fs.read_raw(rel).decode("utf-8-sig"))
    except (OSError, ValueError):
        raw = None
    return arch.load_map(raw)
