"""Independent project reads for handler suggestions and the optional static graph."""
import errno

from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.paths import normalize_rel
from . import settings
from .domain import core, links


def _decode(raw):
    return raw.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')


def read(fs, rel):
    raw = fs.read_raw(rel)
    if len(raw) > READ_TEXT_MAX_BYTES:
        raise OSError(errno.EFBIG, 'limit')
    return raw


def _collect(fs, policy):
    gd, scenes = {}, {}
    try:
        paths = fs.list_files()
    except OSError:
        return gd, scenes
    for rel in paths:
        if not policy.can_read(rel) or not core.is_project_file(rel):
            continue
        try:
            raw = read(fs, rel)
        except OSError:
            continue
        if len(raw) <= settings.PROJECT_SCAN_MAX_BYTES:
            (gd if rel.endswith('.gd') else scenes)['res://'+rel] = _decode(raw)
    return gd, scenes


def handlers(fs, policy, path, rel, raw):
    source = _decode(raw)
    if rel.lower().endswith('.gd'):
        methods = core.prepare_script(source)
        gd, scenes = _collect(fs, policy) if methods else ({}, {})
        return core.script_action(source, path, gd, scenes, methods)
    view = core.prepare_scene(source)
    gd, scenes = _collect(fs, policy) if view[3] else ({}, {})
    attached = {}
    for node, script_res in view[3]:
        key = core.resource_key(script_res)
        script_rel = normalize_rel(key.removeprefix('res://')) if key else None
        if script_rel and policy.can_read(script_rel):
            try:
                attached[key] = _decode(read(fs, script_rel))
            except OSError:
                pass
    return core.scene_action(source, path, view, gd, scenes, attached)


def _read(fs, rel):
    try:
        return read(fs, rel), ''
    except FileNotFoundError:
        return b'', 'not_found'
    except PermissionError:
        return b'', 'denied'
    except OSError as exc:
        return b'', 'file_too_large' if exc.errno == errno.EFBIG else 'unavailable'
    except AppError as exc:
        if exc.kind not in ('not_found', 'denied', 'unavailable'):
            raise
        return b'', exc.kind


def trace(fs, policy, root, raw):
    """A repeated failure stays a failure; only ancestors form cycles."""
    edges, stops = [], []
    visited, active = {}, set()
    remaining = settings.GRAPH_BYTES

    def visit(rel, content=None):
        nonlocal remaining
        if rel in active:
            return 'cycle'
        if rel in visited:
            return visited[rel] or 'shared'
        if len(visited) >= settings.GRAPH_FILES:
            return 'file_limit'
        if remaining <= 0:
            return 'byte_limit'
        if content is None:
            content, error = _read(fs, rel)
            if error:
                visited[rel] = error
                return error
        remaining -= len(content)
        if remaining < 0:
            return 'byte_limit'
        facts, error = links.facts(rel, content)
        visited[rel] = error
        if error:
            return error
        active.add(rel)
        for line, kind, literal in facts:
            if stops:
                break
            if len(edges) == settings.GRAPH_EDGES:
                stops.append(dict(source='res://'+rel, line=line, reason='edge_limit'))
                break
            child, status = links.target(rel, kind, literal, policy)
            edge = dict(source='res://'+rel, line=line, kind=kind)
            edges.append(edge)
            status = status or visit(child)
            edge.update(target='res://'+child if child and status != 'denied' else None, status=status)
        active.remove(rel)
        return 'followed'

    status = visit(root, raw)
    if status != 'followed':
        stops.append(dict(source='res://'+root, line=1, reason=status))
    complete = not stops and all(e['status'] in ('followed', 'shared', 'cycle') for e in edges)
    return dict(complete=complete, edges=edges, stops=stops)
