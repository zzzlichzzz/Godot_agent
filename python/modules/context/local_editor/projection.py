"""Only the approved context projection can leave this module (ADR-0134)."""
import hashlib
import json
import re

from python.kernel.paths import normalize_rel

_TOKEN = re.compile(r'"(?:[^"\\\r\n]|\\.)*"|[;#][^\r\n]*')
_MAX_ITEMS = 32
_MAX_PATH = 1024


def metadata_references(raw, target):
    # Godot writes ConfigFile strings in quotes. Do not load Variants, follow UID
    # links, or accept a substring, comment, or other matching resource path.
    for match in _TOKEN.finditer(raw.decode("utf-8-sig")):
        token = match[0]
        if token.startswith('"res://'):
            try:
                if json.loads(token) == target:
                    return True
            except ValueError:
                continue
    return False


def _scene(value, policy):
    if _path(value) and value.startswith("res://"):
        rel = value[6:]
        if normalize_rel(rel) == rel and ":" not in rel and policy.can_read(rel):
            return value
    return None


def _path(value):
    return isinstance(value, str) and 0 < len(value) <= _MAX_PATH and value.isprintable()


def _items(data, name):
    value = data.get(name)
    return value[:_MAX_ITEMS] if isinstance(value, list) else ()


def editor_fields(data, policy):
    current = _scene(data.get("current_scene"), policy)
    opened = sorted({scene for path in _items(data, "open_scenes") if (scene := _scene(path, policy))})
    nodes = sorted({path for path in _items(data, "selected_nodes") if _path(path)
                    and (path == "." or (normalize_rel(path) == path and ":" not in path))}) if current else []
    return {"current_scene": current, "open_scenes": opened, "selected_nodes": nodes}


def with_revision(fields, previous):
    digest = hashlib.sha256(json.dumps(fields, sort_keys=True).encode("ascii")).hexdigest()
    return {"revision": digest, "unchanged": True} if previous == digest else dict(fields, revision=digest)
