"""Isolated placeholders for PackedScene links that need no source contents."""
import re
from collections import Counter
from typing import NamedTuple

from python.kernel.errors import AppError


_EXT = re.compile(rb'[ \t]*\[ext_resource[ \t]+type="(?P<type>[A-Za-z_][A-Za-z0-9_]*)"'
                  rb'(?P<uid>[ \t]+uid="(?P<uid_value>uid://[a-z0-9]+)")?[ \t]+path="(?P<path>[^"\\\r\n]+)"'
                  rb'[ \t]+id="(?P<id>[A-Za-z0-9_]+)"[ \t]*\][ \t]*')
_HEADER = re.compile(rb'\[gd_scene(?:[ \t]+[^\[\]\r\n]*)?\]')
_ROOT = re.compile(rb'\[node[ \t]+name="[^"\\\r\n]+"(?P<fields>[ \t]+.*)\]')
_TYPE = re.compile(rb'(?<!\S)type="([A-Za-z_][A-Za-z0-9_]*)"(?=\s|$)')
_INSTANCE = re.compile(rb'(?<!\S)instance=ExtResource\("([A-Za-z0-9_]+)"\)(?=\s|$)')
_UID = re.compile(rb'(?<!\S)uid="(uid://[a-z0-9]{1,32})"(?=[ \t\]])')
_BARE_LINK = re.compile(rb'\[node[ \t]+name="(?P<name>[^./:@"%]+)"[ \t]+parent="(?P<parent>[^"\\]+)"'
                        rb'(?:[ \t]+index="[0-9]+")?(?:[ \t]+unique_id=(?P<unique_id>[0-9]+))?'
                        rb'[ \t]+instance=ExtResource\("(?P<id>[A-Za-z0-9_]+)"\)[ \t]*\]')
_SECTION = re.compile(rb'^\[(gd_scene|ext_resource|sub_resource|node|connection|editable)(?:[ \t]|\])')
_PARENT = re.compile(rb'\bparent[ \t]*=[ \t]*"([^"]+)"')
_STRINGS = re.compile(rb'"([^"]*)"')
_UNESCAPED_QUOTE = re.compile(rb'\\.|(")')
_RESOURCE_USE = re.compile(rb'\bExtResource\b(?:[ \t]*\([ \t]*"([A-Za-z0-9_]+)"[ \t]*\))?')
_NODE_PATH_USE = re.compile(rb'\bNodePath[ \t\r\n]*\([ \t\r\n]*(?:"([^"]*)"[ \t\r\n]*)?(\))?')


class SavedLink(NamedTuple):
    path: str
    uid: bytes
    nodes: frozenset[tuple[bytes, bytes, bytes | None]]


def _operation_paths(operations):
    return {op[key] for op in operations for key in ('node', 'parent', 'source', 'target') if key in op}


def _touches(instance, paths):
    return any(path == instance or path.startswith(instance + '/') for path in paths)


def reference_sources(action):
    operations = action['operations']
    if any(op['op'] == 'reparent_node' for op in operations):
        return set()  # Later paths can refer to a moved instance.
    paths = _operation_paths(operations)
    candidates, edited = set(), set()
    for op in operations:
        if op['op'] != 'instantiate_scene':
            continue
        instance = op['name'] if op['parent'] == '.' else op['parent'] + '/' + op['name']
        chosen = edited if _touches(instance, paths) else candidates
        chosen.add(op['source_scene'][6:])
    return candidates - edited


def _scan_saved_links(raw, *, check_uses=True):
    """Return only provable bare instance blocks, never infer unknown uses of an id."""
    resources, uses, bare, required_names = {}, Counter(), [], set()
    link, in_string = None, False
    if check_uses and b'\\' in raw:
        return None  # the loaded-scene guard will reject encoded text
    if check_uses:
        for value, closed in _NODE_PATH_USE.findall(raw):
            if not closed:
                return None
            required_names.update(value.split(b':', 1)[0].split(b'/'))
    for line in raw.splitlines():
        line = line.strip()
        if not in_string and (not line or line.startswith(b';')):
            continue
        section = _SECTION.match(line) if not in_string else None
        quotes = (sum(bool(m[1]) for m in _UNESCAPED_QUOTE.finditer(line))
                  if b'\\' in line else line.count(b'"'))
        in_string ^= quotes % 2 == 1
        if section:
            if link:
                bare.append(link)
            link = _BARE_LINK.fullmatch(line)
            if section[1] == b'ext_resource':
                ref = _EXT.fullmatch(line)
                if not ref or ref['id'] in resources:
                    return None
                resources[ref['id']] = (line, ref)
                continue
            if section[1] == b'node':
                if parent := _PARENT.search(line):
                    required_names.update(parent[1].split(b'/'))
            elif section[1] in (b'connection', b'editable'):
                for value in _STRINGS.findall(line):
                    required_names.update(value.split(b'/'))
        else:
            link = None  # a property body may depend on the source's real defaults
            if check_uses:
                for value in _STRINGS.findall(line):
                    required_names.update(value.split(b'/')[:-1])
        if check_uses:
            for use in _RESOURCE_USE.finditer(line):
                if use[1] is None:
                    return None
                uses[use[1]] += 1
    if in_string:
        return None
    if link:
        bare.append(link)
    return resources, uses, bare, required_names


def saved_links(action, raw):
    """Select saved declarations that are only used as untouched, simple instances."""
    operations = action['operations']
    if b'type="PackedScene"' not in raw or any(op['op'] == 'reparent_node' for op in operations):
        return {}
    if (scan := _scan_saved_links(raw)) is None:
        return {}
    resources, uses, bare, required_names = scan
    paths = _operation_paths(operations)
    declarations = Counter(ref['path'] for _, ref in resources.values())
    nodes = {}
    for row in bare:
        name, parent = row['name'], row['parent']
        path = name if parent == b'.' else parent + b'/' + name
        if name not in required_names and not _touches(path.decode('utf-8'), paths):
            nodes.setdefault(row['id'], set()).add((name, parent, row['unique_id']))
    return {line: SavedLink(ref['path'][6:].decode('utf-8'), ref['uid_value'] or b'', frozenset(nodes[key]))
            for key, (line, ref) in resources.items()
            if ref['type'] == b'PackedScene' and ref['path'].startswith(b'res://') and ref['path'].lower().endswith(b'.tscn')
            and declarations[ref['path']] == 1 and key in nodes and len(nodes[key]) == uses[key]}


def check_saved_links(raw, originals):
    """The engine must retain each original bare node and its exact link identity."""
    scan = _scan_saved_links(raw, check_uses=False)
    if scan is None:
        raise AppError('conflict', 'Godot изменил формат сохранённых PackedScene-ссылок')
    resources, _, bare, _ = scan
    actual = {(row['name'], row['parent'], ref['path'], ref['uid_value'] or b''): row['unique_id']
              for row in bare if row['id'] in resources
              for _, ref in (resources[row['id']],) if ref['type'] == b'PackedScene'}
    for original in originals:
        uri = b'res://' + original.path.encode('utf-8')
        for name, parent, unique_id in original.nodes:
            expected = (name, parent, uri, original.uid)
            if expected not in actual or (unique_id is not None and actual[expected] != unique_id):
                raise AppError('conflict', 'Godot не сохранил исходную PackedScene-ссылку: ' + uri.decode('utf-8'))


def check_reference_asset(rel, raw):
    """Only path-bearing text references can guard a non-loaded dependency."""
    if b'\\' in raw:
        raise AppError('denied', 'Экранированная ссылка не изолирована: res://' + rel)
    if any(line.lstrip().startswith(b'[ext_resource') and not _EXT.fullmatch(line) for line in raw.splitlines()):
        raise AppError('denied', 'Неканоническая ссылка на ресурс: res://' + rel,
                       hint='Для существующей зависимости нужен явный path, а не один UID.')


def _uid_field(uid):
    return b' uid="' + uid + b'"' if uid else b''


def placeholder(rel, raw):
    """Keep only the root's native type (if declared) and the real scene UID."""
    lines = [line.strip() for line in raw.removeprefix(b'\xef\xbb\xbf').splitlines()]
    head = next((line for line in lines if line and not line.startswith(b';')), b'')
    root = _ROOT.fullmatch(next((line for line in lines if line.startswith(b'[node ')), b''))
    fields = root['fields'] if root else b''
    node_type, instance = _TYPE.search(fields), _INSTANCE.search(fields)
    inherited = instance and any((ref := _EXT.fullmatch(line)) and ref['id'] == instance[1]
                                  and ref['type'] == b'PackedScene' and ref['path'].lower().endswith(b'.tscn')
                                  for line in lines)
    if (not _HEADER.fullmatch(head) or not root or re.search(rb'(?<!\S)parent[ \t]*=', fields)
            or not (node_type or inherited) or (node_type and instance)):
        raise AppError('invalid_input', 'Некорректный корень PackedScene: res://' + rel)
    uid = match[1] if (match := _UID.search(head)) else b''
    kind = node_type[1] if node_type else b'Node'
    scene = b'[gd_scene format=3' + _uid_field(uid) + b']\n\n[node name="Reference" type="' + kind + b'"]\n'
    return scene, uid


def restore_link_uids(raw, original_uids):
    """Never publish a UID generated only inside the temporary project."""
    lines = []
    for line in raw.splitlines(keepends=True):
        ref = _EXT.fullmatch(line.rstrip(b'\r\n'))
        if ref and ref['type'] == b'PackedScene' and ref['path'] in original_uids:
            start = ref.end('type') + 1
            end = ref.end('uid') if ref['uid'] else start
            line = line[:start] + _uid_field(original_uids[ref['path']]) + line[end:]
        lines.append(line)
    return b''.join(lines)
