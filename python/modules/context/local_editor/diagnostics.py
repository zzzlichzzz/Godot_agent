"""Bounded public diagnostic projection; engine messages are untrusted data."""
import re

from .projection import _scene

MAX_ITEMS = 32
MAX_STACK = 6
MAX_MESSAGE = 1024
_KINDS = {0: "error", 1: "warning", 2: "script_error", 3: "shader_error"}
_RUN_ID = re.compile(r"[0-9a-f]{32}")
_REPORT_REVISION = re.compile(r"[0-9a-f]{64}")
_REASONS = {"not_running", "awaiting_runtime", "capturing", "paused", "stopped", "custom_launch",
            "custom_main_loop", "debugger_unavailable"}
_SECRET = re.compile(
    r"(?i)\b(?:authorization[\"']?\s*[:=]\s*(?:(?:bearer|basic)\s+)?|bearer\s+|"
    r"(?:api[_-]?key|access[_-]?token|password|secret|token)[\"']?\s*[:=]\s*)"
    r'''(?:"[^"]*"?|'[^']*'?|[^\s,;}]+)|\b(?:sk-[\w-]{12,}|(?:gh[pousr]_|github_pat_)\w{16,})\b''')
# Godot paths may contain spaces even when the message uses no quotes. Err
# on the side of suppressing trailing prose for ambiguous private paths.
_ABSOLUTE = re.compile(r"(?i)(?:\b[a-z]:[\\/]|\\\\|file://|user://|(?<![:\w/])/)[^\r\n<>\"']+")
_PROJECT = re.compile(r"res://[^\r\n<>\"')\],;]+")


def _integer(value, maximum=2**31 - 1):
    return min(max(value, 0), maximum) if type(value) is int else 0


def _text(value, policy):
    if not isinstance(value, str):
        return ""
    # Redact before truncation, so a boundary cannot leave half of a credential.
    text = _SECRET.sub("[redacted]", value[:8192])
    text = _PROJECT.sub(lambda m: m[0] if _path(m[0], policy) else "[private path]", text)
    text = _ABSOLUTE.sub("[external path]", text)
    return " ".join(text.split())[:MAX_MESSAGE]


def _path(value, policy):
    path = _scene(value, policy)
    return path if path and path[6:].split("/", 1)[0].lower() != ".godot" else None


def _location(raw, policy):
    if not isinstance(raw, dict):
        return None
    path = _path(raw.get("file"), policy)
    if path is None:
        return None
    function = raw.get("function", "")
    # Function names, not arbitrary source expressions or formatted backtraces.
    function = function if isinstance(function, str) and re.fullmatch(r"[\w:@.<>-]{1,96}", function) else ""
    return {"path": path, "line": _integer(raw.get("line")), "function": function}


def _item(raw, source, policy):
    if not isinstance(raw, dict) or type(raw.get("type")) is not int or raw["type"] not in _KINDS:
        return None
    file = raw.get("file", "")
    if isinstance(file, str) and file.startswith("res://") and not _path(file, policy):
        return None
    frames = raw.get("stack", [])
    frames = frames[:MAX_STACK] if isinstance(frames, list) else []
    # A private script cannot leak its error text through an otherwise public caller.
    if any(isinstance(f, dict) and isinstance(f.get("file"), str)
           and f["file"].startswith("res://") and not _path(f["file"], policy) for f in frames):
        return None
    stack = [location for frame in frames if (location := _location(frame, policy))]
    location = _location(raw, policy)
    message = _text(raw.get("message"), policy)
    if not message:
        return None
    return {"id": _integer(raw.get("sequence")), "source": source, "kind": _KINDS[raw["type"]],
            "message": message, "location": location, "stack": stack}


def fields(data, policy):
    version = data.get("engine_version")
    version = version if isinstance(version, str) and re.fullmatch(r"[0-9][\w.+() -]{0,95}", version) else None
    result = {"engine_version": version, "untrusted": True, "items": [], "dropped": 0,
              "runtime": {"running": data.get("running") is True, "status": "debugger_unavailable"}}
    runtime = data.get("runtime", {})
    status = runtime.get("status") if isinstance(runtime, dict) else None
    if isinstance(status, str) and status in _REASONS:
        result["runtime"]["status"] = status
    run_id = runtime.get("run_id") if isinstance(runtime, dict) else None
    if isinstance(run_id, str) and _RUN_ID.fullmatch(run_id):
        result["runtime"]["run_id"] = run_id
    # A failed build can prevent a new launch. Give its current errors priority
    # over a full queue of diagnostics retained from a stopped game.
    for source in ("editor", "runtime", "build"):
        part = data.get(source, {})
        if not isinstance(part, dict):
            continue
        if source == "build":
            if "build" not in data:
                continue
            result["dotnet_build"] = "report" if part.get("status") == "report" else "unavailable"
            if result["dotnet_build"] != "report":
                continue
            report_revision = part.get("revision")
            if isinstance(report_revision, str) and _REPORT_REVISION.fullmatch(report_revision):
                result["dotnet_build_revision"] = report_revision
        items = part.get("items", [])
        if not isinstance(items, list):
            continue
        result["dropped"] += _integer(part.get("dropped")) + max(0, len(items) - MAX_ITEMS)
        for raw in items[-MAX_ITEMS:]:
            item = _item(raw, "editor" if source == "build" else source, policy)
            if item is not None:
                result["items"].append(item)
    result["dropped"] += max(0, len(result["items"]) - MAX_ITEMS)
    result["items"] = result["items"][-MAX_ITEMS:]
    return result
