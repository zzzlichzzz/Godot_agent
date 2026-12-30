"""Resolve only explicit project paths in the supported saved formats."""
from itertools import islice

from python.formats import csharp, tscn_links
from python.formats.csharp.resource_paths import resource_links as cs_links
from python.formats.gdscript.resource_links import resource_links as gd_links
from python.kernel.paths import normalize_rel
from .. import settings


SUPPORTED = ('.tscn', '.tres', '.gd', '.cs')
_LOCAL = ('instance', 'resource', 'script', 'preload', 'extends')


def target(source, kind, path, policy):
    if path is None:
        return None, 'dynamic'
    if path.startswith('uid://'):
        return None, 'uid'
    local = kind in _LOCAL and not path.startswith('res://')
    value = path.removeprefix('res://')
    if (not value or value.startswith('/') or value.endswith('/') or ':' in value or '\\' in value
            or value != value.strip() or any(ord(ch) < 32 for ch in value)):
        return None, 'denied'
    if local and '/' in source:
        value = source.rsplit('/', 1)[0] + '/' + value
    rel = normalize_rel(value)
    if (not rel or not policy.can_read(rel) or any(
            p.lower() in ('.git', '.godot', '.import', '__pycache__') or p.endswith((' ', '.'))
            for p in rel.split('/'))):
        return None, 'denied'
    if len(rel) > settings.GRAPH_PATH_CHARS:
        return None, 'path_limit'
    return rel, '' if rel.lower().endswith(SUPPORTED) else 'unsupported'


def facts(rel, raw):
    if len(raw) > settings.PROJECT_SCAN_MAX_BYTES:
        return (), 'file_too_large'
    if b'\x00' in raw:
        return (), 'invalid'
    try:
        text = raw.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
        if rel.lower().endswith('.cs'):
            rows = cs_links(text)
        elif rel.lower().endswith('.gd'):
            rows = gd_links(text)
        else:
            rows = tscn_links.scene(text, rel.lower().endswith('.tres'))
        # Release parse trees before descending. Keep one extra row to report truncation.
        return list(islice(rows, settings.GRAPH_EDGES + 1)), ''
    except csharp.ParserUnavailable:
        return (), 'parser_unavailable'
    except (ValueError, csharp.IncompleteSource):
        return (), 'invalid'
