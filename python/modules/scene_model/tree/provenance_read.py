"""Bounded project reads for the opt-in static scene provenance view."""
import errno

from python.formats import tscn
from python.kernel.paths import normalize_rel


SOURCE_LIMIT = 16


def snapshot(raw, rel, ctx):
    root_path = 'res://' + rel
    source_texts = {}
    source_status = {}
    queue = [(root_path, raw, 0)]
    seen = {root_path}
    while queue and len(source_texts) < SOURCE_LIMIT:
        path, value, depth = queue.pop(0)
        try:
            text = value.decode('utf-8-sig', errors='replace') if isinstance(value, bytes) else value
            linked = tscn.provenance(text)['instance_paths']
        except (UnicodeError, ValueError):
            source_status[path] = 'invalid'
            continue
        source_texts[path] = value
        source_status[path] = 'available'
        if depth >= 8:
            for linked_path in linked:
                source_status.setdefault(linked_path, 'limit')
            continue
        for linked_path in linked:
            if linked_path in seen:
                continue
            seen.add(linked_path)
            value_path = linked_path.removeprefix('res://')
            linked_rel = normalize_rel(value_path) if linked_path.startswith('res://') else None
            if linked_rel is None or ctx.path_policy.deny_reason(linked_rel):
                source_status[linked_path] = 'denied'
                continue
            if len(seen) > SOURCE_LIMIT:
                source_status[linked_path] = 'limit'
                continue
            try:
                linked_raw = ctx.port('fs').read_raw(linked_rel)
            except FileNotFoundError:
                source_status[linked_path] = 'missing'
                continue
            except PermissionError:
                source_status[linked_path] = 'denied'
                continue
            except OSError as exc:
                source_status[linked_path] = 'invalid' if exc.errno == errno.EFBIG else 'unavailable'
                continue
            queue.append((linked_path, linked_raw, depth + 1))
    return source_texts, source_status
