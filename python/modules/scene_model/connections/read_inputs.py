"""Bounded scene and script reads for the optional connection analysis."""
import errno

from python.formats import tscn
from python.kernel.paths import normalize_rel
from python.kernel.limits import READ_TEXT_MAX_BYTES


SCENE_LIMIT = 16
SCRIPT_LIMIT = 32
DEPTH_LIMIT = 8


def _read(rel, ctx):
    try:
        value = ctx.port('fs').read_raw(rel)
        if len(value) > READ_TEXT_MAX_BYTES:
            return None, 'limit'
        return value, 'available'
    except FileNotFoundError:
        return None, 'missing'
    except PermissionError:
        return None, 'denied'
    except OSError as exc:
        return None, 'invalid' if exc.errno == errno.EFBIG else 'unavailable'


def _path(value):
    if not value or not value.startswith('res://'):
        return None
    return normalize_rel(value.removeprefix('res://'))


def collect(raw, rel, ctx):
    root = 'res://' + rel
    scenes = {root: raw}
    scene_status = {root: 'current'}
    scripts = {}
    script_status = {}
    queue = [(root, raw, 0)]
    while queue and len(scenes) <= SCENE_LIMIT:
        scene_path, value, depth = queue.pop(0)
        text = value.decode('utf-8-sig', errors='replace')
        ext, nodes, _ = tscn.fields(text)
        for node in nodes:
            script_path = _path(ext.get(node.get('script_id'), {}).get('path'))
            if script_path and script_path not in scripts and len(scripts) < SCRIPT_LIMIT:
                script_value, status = _read(script_path, ctx)
                full = 'res://' + script_path
                script_status[full] = status
                if script_value is not None:
                    scripts[full] = script_value
        if depth >= DEPTH_LIMIT:
            continue
        for linked in tscn.provenance(text)['instance_paths']:
            linked_rel = _path(linked)
            if linked_rel is None:
                continue
            linked_path = 'res://' + linked_rel
            if linked_path in scenes or linked_path in scene_status:
                continue
            if len(scenes) >= SCENE_LIMIT:
                scene_status[linked_path] = 'limit'
                continue
            value, status = _read(linked_rel, ctx)
            scene_status[linked_path] = status
            if value is not None:
                scenes[linked_path] = value
                queue.append((linked_path, value, depth + 1))
    return scenes, scene_status, scripts, script_status
