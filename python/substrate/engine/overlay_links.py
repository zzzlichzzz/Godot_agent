"""Isolated placeholders for scenes whose instances are placed but not edited."""
import re

from python.kernel.errors import AppError


_EXT = re.compile(rb'[ \t]*\[ext_resource[ \t]+type="(?P<type>[A-Za-z_][A-Za-z0-9_]*)"'
                  rb'(?P<uid>[ \t]+uid="uid://[a-z0-9]+")?[ \t]+path="(?P<path>[^"\\\r\n]+)"'
                  rb'[ \t]+id="(?P<id>[A-Za-z0-9_]+)"[ \t]*\][ \t]*')
_HEADER = re.compile(rb'\[gd_scene(?:[ \t]+[^\[\]\r\n]*)?\]')
_ROOT = re.compile(rb'\[node[ \t]+name="[^"\\\r\n]+"(?P<fields>[ \t]+.*)\]')
_TYPE = re.compile(rb'(?<!\S)type="([A-Za-z_][A-Za-z0-9_]*)"(?=\s|$)')
_INSTANCE = re.compile(rb'(?<!\S)instance=ExtResource\("([A-Za-z0-9_]+)"\)(?=\s|$)')
_UID = re.compile(rb'(?<!\S)uid="(uid://[a-z0-9]{1,32})"(?=[ \t\]])')


def reference_sources(action):
    operations = action['operations']
    if any(op['op'] == 'reparent_node' for op in operations):
        return set()  # Later paths can refer to a moved instance.
    paths = {op[key] for op in operations for key in ('node', 'parent', 'source', 'target') if key in op}
    candidates, edited = set(), set()
    for op in operations:
        if op['op'] != 'instantiate_scene':
            continue
        instance = op['name'] if op['parent'] == '.' else op['parent'] + '/' + op['name']
        chosen = edited if any(p == instance or p.startswith(instance + '/') for p in paths) else candidates
        chosen.add(op['source_scene'][6:])
    return candidates - edited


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
