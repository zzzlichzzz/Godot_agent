"""Isolated placeholders for PackedScene links that need no source contents."""
import os
import re
from collections import Counter
from typing import NamedTuple

from python.kernel.errors import AppError
from .overlay_resources import OVERRIDE, Scalar, check_overrides, local_resources, scalar_override


_EXT = re.compile(rb'[ \t]*\[ext_resource[ \t]+type="(?P<type>[A-Za-z_][A-Za-z0-9_]*)"'
                  rb'(?P<uid>[ \t]+uid="(?P<uid_value>uid://[a-z0-9]+)")?[ \t]+path="(?P<path>[^"\\\r\n]+)"'
                  rb'[ \t]+id="(?P<id>[A-Za-z0-9_]+)"[ \t]*\][ \t]*')
_ROOT = re.compile(rb'\[node[ \t]+name="[^"\\\r\n]+"(?P<fields>[ \t]+.*)\]')
_BARE_LINK = re.compile(rb'\[node[ \t]+name="(?P<name>[^./:@"%]+)"[ \t]+parent="(?P<parent>[^"\\]+)"'
                        rb'(?:[ \t]+index="[0-9]+")?(?:[ \t]+unique_id=(?P<unique_id>[0-9]+))?'
                        rb'[ \t]+instance=ExtResource\("(?P<id>[A-Za-z0-9_]+)"\)[ \t]*\]')
_SECTION = re.compile(rb'^\[(gd_scene|ext_resource|sub_resource|node|connection|editable)(?:[ \t]|\])')
_PARENT = re.compile(rb'\bparent[ \t]*=[ \t]*"([^"]+)"')
_STRINGS = re.compile(rb'"([^"]*)"')
_UNESCAPED_QUOTE = re.compile(rb'\\.|(")')
_RESOURCE_USE = re.compile(rb'\bExtResource\b(?:[ \t]*\([ \t]*"([A-Za-z0-9_]+)"[ \t]*\))?')
_NODE_PATH_USE = re.compile(rb'\bNodePath[ \t\r\n]*\([ \t\r\n]*(?:"([^"]*)"[ \t\r\n]*)?(\))?')
_NODE_PORTS = re.compile(rb'(?<!\S)node_paths=PackedStringArray\(("[A-Za-z_]\w*"(?:, "[A-Za-z_]\w*")*)\)(?=[ \t\]])')
_PORT_VALUE = re.compile(rb'([A-Za-z_]\w*)[ \t]*=[ \t]*NodePath\("([^":%/]+(?:/[^":%/]+)*)"\)')
_PORT_PARENT = re.compile(rb'(?:[ \t]+type="[A-Za-z_]\w*")?[ \t]+parent="([^"\\]+)"(?=[ \t]|$)')
_PORT_SEGMENT = re.compile(rb'[^./:%@"\\\r\n]+')
# Empty parent identifies the inherited root, distinct from a child of '.'.
_INHERITED = re.compile(rb'\[node name="(?P<name>[^./:"%\\]+)"(?P<parent>)(?: unique_id=(?P<unique_id>[0-9]+))?'
                        rb' instance=ExtResource\("(?P<id>[A-Za-z0-9_]+)"\)\]')


class SavedLink(NamedTuple):
    path: str
    uid: bytes
    nodes: frozenset[tuple[bytes, bytes, bytes | None]]
    overrides: tuple = ()

    @property
    def inherited_root(self):
        return any(not parent for _, parent, _ in self.nodes)


def _operation_paths(operations):
    nodes = {op[key] for op in operations for key in ('node', 'parent', 'source', 'target') if key in op}
    # A reference may use the native type of a linked root, but not a placeholder's interior.
    ports = {op['value']['value'] for op in operations
             if op['op'] == 'set_node_property' and op['value']['type'] == 'NodePath'}
    return nodes, ports


def _touches(instance, nodes, ports):
    return instance in nodes or any(path.startswith(instance + '/') for path in nodes | ports)


def reference_sources(action):
    if action['action'] not in ('create_scene', 'edit_scene'):
        return set()  # Resource targets are property-component lists, not node paths.
    operations = action['operations']
    if any(op['op'] == 'reparent_node' for op in operations):
        return set()  # Later paths can refer to a moved instance.
    nodes, ports = _operation_paths(operations)
    candidates, edited = set(), set()
    for op in operations:
        if op['op'] != 'instantiate_scene':
            continue
        instance = op['name'] if op['parent'] == '.' else op['parent'] + '/' + op['name']
        chosen = edited if _touches(instance, nodes, ports) else candidates
        chosen.add(op['source_scene'][6:])
    return candidates - edited


def check_instance_dependencies(pending, target, graph):
    """Follow loaded and reference-only edges before building a placeholder."""
    seen = set()
    while pending:
        rel = pending.pop()
        if os.path.normcase(rel) == os.path.normcase(target):
            raise AppError('invalid_input', 'Вставка PackedScene создаёт цикл зависимости сцен.')
        if rel not in seen:
            seen.add(rel)
            pending.update(graph[rel])


def _scene_lines(raw):
    in_string = False
    for index, line in enumerate(raw.splitlines()):
        line = line.strip()
        if not in_string and (not line or line.startswith(b';')):
            continue
        section = _SECTION.match(line) if not in_string else None
        yield index, line, section[1] if section else None, in_string
        quotes = (sum(bool(m[1]) for m in _UNESCAPED_QUOTE.finditer(line))
                  if b'\\' in line else line.count(b'"'))
        in_string ^= quotes % 2 == 1
    if in_string:
        yield None, None, None, True


def relative_node_port_lines(raw):
    """Identify in-scene parent steps in canonical serialized Node fields, not resource paths."""
    if b'NodePath("..' not in raw:
        return set()
    result, ports, depth = set(), set(), 0
    for index, line, section, quoted in _scene_lines(raw):
        if line is None:
            return set()
        if quoted:
            continue
        if section or line.startswith(b'['):
            ports, depth = set(), 0
            if section == b'node' and (header := _ROOT.fullmatch(line)) \
                    and (parent := _PORT_PARENT.match(header['fields'])) and (declared := _NODE_PORTS.search(line)):
                parts = parent[1].split(b'/')
                if parent[1] == b'.' or all(_PORT_SEGMENT.fullmatch(part) for part in parts):
                    depth = 1 if parent[1] == b'.' else len(parts) + 1
                    ports = set(_STRINGS.findall(declared[1]))
        elif ports and (match := _PORT_VALUE.fullmatch(line)) and match[1] in ports:
            parts = match[2].split(b'/')
            up = next((index for index, part in enumerate(parts) if part != b'..'), len(parts))
            if 0 < up <= depth and all(_PORT_SEGMENT.fullmatch(part) for part in parts[up:]):
                result.add(index)
    return result


def _scan_saved_links(raw, *, check_uses=True, scalars=False, inherited=False):
    """Return only provable bare instance blocks, never infer unknown uses of an id."""
    resources, uses, bare, required_names = {}, Counter(), [], set()
    root_only_paths, ports = Counter(), set()
    link = None
    fields, overrides = {}, {}
    first_node = True

    def finish():
        if link:
            bare.append(link)
            if fields:
                overrides[(link['name'], link['parent'], link['id'])] = tuple(fields.items())

    if check_uses and b'\\' in raw:
        return None  # the loaded-scene guard will reject encoded text
    for _, line, section, quoted in _scene_lines(raw):
        if line is None:
            return None
        if section:
            finish()
            link = _BARE_LINK.fullmatch(line)
            fields = {}
            ports = set()
            if section == b'ext_resource':
                ref = _EXT.fullmatch(line)
                if not ref or ref['id'] in resources:
                    return None
                resources[ref['id']] = (line, ref)
                continue
            if section == b'node':
                if first_node and inherited:
                    link = _INHERITED.fullmatch(line)
                first_node = False
                if parent := _PARENT.search(line):
                    required_names.update(parent[1].split(b'/'))
                if declared := _NODE_PORTS.search(line):
                    ports = set(_STRINGS.findall(declared[1]))
            elif section in (b'connection', b'editable'):
                for value in _STRINGS.findall(line):
                    required_names.update(value.split(b'/'))
        else:
            field = None
            if link and not quoted:
                if resource := OVERRIDE.fullmatch(line):
                    field = resource.groups()
                elif scalars:
                    field = scalar_override(line)
            if field and field[0] not in fields:
                fields[field[0]] = field[1]
            else:
                link = None  # unproved properties still require the source's real defaults
            if check_uses:
                if not quoted and ports and (match := _PORT_VALUE.fullmatch(line)) and match[1] in ports:
                    root_only_paths[match[2]] += 1
                for value in _STRINGS.findall(line):
                    required_names.update(value.split(b'/')[:-1])
        if check_uses:
            for use in _RESOURCE_USE.finditer(line):
                if use[1] is None:
                    return None
                uses[use[1]] += 1
    if check_uses:
        for value, closed in _NODE_PATH_USE.findall(raw):
            if not closed:
                return None
            segments = value.split(b':', 1)[0].split(b'/')
            if root_only_paths[value]:
                # A marked, canonical node property can point at a bare instance root.
                root_only_paths[value] -= 1
                segments = segments[:-1]
            required_names.update(segments)
    finish()
    return resources, uses, bare, required_names, overrides


def adds_root_children(operations):
    return bool(operations) and all(op['op'] == 'add_node' and op['parent'] == '.' for op in operations)


def saved_links(action, raw, *, scalars=False, allow_inherited=True):
    """Select saved declarations that are only used as untouched, simple instances."""
    operations = action['operations']
    if b'type="PackedScene"' not in raw or any(op['op'] == 'reparent_node' for op in operations):
        return {}
    inherited = scalars and allow_inherited and adds_root_children(operations)
    if (scan := _scan_saved_links(raw, scalars=scalars, inherited=inherited)) is None:
        return {}
    resources, uses, bare, required_names, overrides = scan
    local = local_resources(raw) if overrides else {}
    paths, ports = _operation_paths(operations)
    declarations = Counter(ref['path'] for _, ref in resources.values())
    nodes = {}
    for row in bare:
        name, parent = row['name'], row['parent']
        path = name if parent in (b'', b'.') else parent + b'/' + name
        fields = overrides.get((name, parent, row['id']), ())
        if (name not in required_names and not _touches(path.decode('utf-8'), paths, ports)
                and all(isinstance(key, Scalar) or key in local for _, key in fields)):
            nodes.setdefault(row['id'], set()).add((name, parent, row['unique_id']))
    return {line: SavedLink(ref['path'][6:].decode('utf-8'), ref['uid_value'] or b'', frozenset(nodes.get(key, ())),
                           tuple((name, parent, fields) for (name, parent, resource), fields in overrides.items()
                                 if resource == key))
            for key, (line, ref) in resources.items()
            if ref['type'] == b'PackedScene' and ref['path'].startswith(b'res://') and ref['path'].lower().endswith(b'.tscn')
            and declarations[ref['path']] == 1 and len(nodes.get(key, ())) == uses[key]}


def check_saved_links(raw, originals, original_raw=b''):
    """The engine must retain each original bare node and its exact link identity."""
    scan = _scan_saved_links(raw, check_uses=False, scalars=True, inherited=True)
    if scan is None:
        raise AppError('conflict', 'Godot изменил формат сохранённых PackedScene-ссылок')
    resources, _, bare, _, overrides = scan
    actual = {}
    for row in bare:
        if row['id'] not in resources: continue
        _, ref = resources[row['id']]
        if ref['type'] != b'PackedScene': continue
        key = (row['name'], row['parent'], ref['path'], ref['uid_value'] or b'')
        if key in actual:
            raise AppError('conflict', 'Неоднозначная сохранённая PackedScene-ссылка.')
        actual[key] = row['unique_id']
    for original in originals:
        uri = b'res://' + original.path.encode('utf-8')
        for name, parent, unique_id in original.nodes:
            expected = (name, parent, uri, original.uid)
            if expected not in actual or (unique_id is not None and actual[expected] != unique_id):
                raise AppError('conflict', 'Godot не сохранил исходную PackedScene-ссылку: ' + uri.decode('utf-8'))
        saved = {(name, parent): fields for (name, parent, key), fields in overrides.items()
                 if key in resources and resources[key][1]['path'] == uri}
        if original.overrides or saved:
            expected = {(name, parent): () for name, parent, _ in original.nodes}
            expected.update({(name, parent): fields for name, parent, fields in original.overrides})
            check_overrides(original_raw, raw, expected, saved)


def check_reference_asset(rel, raw):
    """Only path-bearing text references can guard a non-loaded dependency."""
    if b'\\' in raw:
        raise AppError('denied', 'Экранированная ссылка не изолирована: res://' + rel)
    if any(line.lstrip().startswith(b'[ext_resource') and not _EXT.fullmatch(line) for line in raw.splitlines()):
        raise AppError('denied', 'Неканоническая ссылка на ресурс: res://' + rel,
                       hint='Для существующей зависимости нужен явный path, а не один UID.')


def _uid_field(uid):
    return b' uid="' + uid + b'"' if uid else b''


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
