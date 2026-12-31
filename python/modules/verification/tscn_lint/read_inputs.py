"""Read-port orchestration only; path policy is kernel, syntax is formats."""
import errno

from python.formats import tscn_lint_syntax as fmt
from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.paths import normalize_rel


def _rel(path, ctx):
    rel = normalize_rel(path[len('res://'):])
    if rel is None:
        raise AppError('denied', 'путь ресурса вне проекта')
    reason = ctx.path_policy.deny_reason(rel)
    if reason:
        raise AppError('denied', reason)
    return rel


def _valid_uid(value):
    return (isinstance(value, str) and value.startswith('uid://')
            and fmt.valid_uid_match(value[len('uid://'):]) is not None)


def _uid_from_text(text):
    stripped = text.strip()
    if _valid_uid(stripped):
        return stripped
    for line in text.splitlines():
        uid = fmt.attrs(line).get('uid')
        if _valid_uid(uid):
            return uid
    return None


def _resource_uid(rel, fs, ctx, scene_text=None):
    if scene_text is not None:
        uid = _uid_from_text(scene_text)
        if uid:
            return uid
    suffix = rel.lower().rsplit('.', 1)[-1] if '.' in rel else ''
    if suffix in ('tscn', 'scn'):
        candidates = (rel + '.uid',)
    elif suffix == 'tres':
        candidates = (rel, rel + '.uid')
    else:
        candidates = (rel + '.uid', rel + '.import')
    for candidate in candidates:
        safe = _rel('res://' + candidate, ctx)
        if not fs.is_file(safe):
            continue
        raw = fs.read_raw(safe)
        if len(raw) > READ_TEXT_MAX_BYTES:
            continue
        uid = _uid_from_text(raw.decode('utf-8', errors='replace'))
        if uid:
            return uid
    return None


def gather(text, planned_paths, ctx):
    fs = ctx.port('fs')
    existing, instances, resource_uids = set(), {}, {}
    planned = {p.replace('res://', '').replace('\\', '/').strip('/').lower()
               for p in planned_paths}
    for token in fmt.ext_finditer(text):
        attrs = fmt.attrs(token.group(1))
        path = attrs.get('path')
        if not isinstance(path, str) or not path.startswith('res://'):
            continue
        raw_rel = path[len('res://'):]
        rel = _rel(path, ctx)
        key = raw_rel.replace('\\', '/').strip('/')
        if key.lower() not in planned and fs.is_file(rel):
            existing.add(key)
            scene_text = None
            if fmt.is_scene_path(path) and raw_rel not in instances:
                try:
                    raw = fs.read_raw(rel)
                except (FileNotFoundError, PermissionError):
                    instances[raw_rel] = None
                else:
                    if len(raw) > READ_TEXT_MAX_BYTES:
                        raise OSError(errno.EFBIG, 'файл больше лимита чтения')
                    # Old io.open(... UTF-8/errors=replace) used universal newlines.
                    scene_text = raw.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
                    instances[raw_rel] = scene_text
            elif fmt.is_scene_path(path):
                scene_text = instances.get(raw_rel)
            uid = _resource_uid(rel, fs, ctx, scene_text)
            if uid:
                resource_uids[key.lower()] = uid
    classes = ctx.port('api_cache').classes()
    return existing, instances, classes, resource_uids
