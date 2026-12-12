"""Isolated placeholders for PackedScene links that need no source contents."""
import re
from collections import Counter
from typing import NamedTuple

from python.kernel.errors import AppError
from .overlay_scripts import ASSIGN
from .overlay_resources import OVERRIDE, check_resources, local_resources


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
_NODE_PORTS = re.compile(rb'(?<!\S)node_paths=PackedStringArray\(("[A-Za-z_]\w*"(?:, "[A-Za-z_]\w*")*)\)(?=[ \t\]])')
_PORT_VALUE = re.compile(rb'([A-Za-z_]\w*)[ \t]*=[ \t]*NodePath\("([^":%/]+(?:/[^":%/]+)*)"\)')
_PORT_PARENT = re.compile(rb'(?:[ \t]+type="[A-Za-z_]\w*")?[ \t]+parent="([^"\\]+)"(?=[ \t]|$)')
_PORT_SEGMENT = re.compile(rb'[^./:%@"\\\r\n]+')
_SCRIPT_KEY = re.compile(rb'^(?:script|"script")(?=[ \t=]|$)')


class SavedLink(NamedTuple):
    path: str
    uid: bytes
    nodes: frozenset[tuple[bytes, bytes, bytes | None]]
    overrides: tuple = ()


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


def _scan_saved_links(raw, *, check_uses=True):
    """Return only provable bare instance blocks, never infer unknown uses of an id."""
    resources, uses, bare, required_names = {}, Counter(), [], set()
    root_only_paths, ports = Counter(), set()
    link = None
    fields, overrides = [], {}
    if check_uses and b'\\' in raw:
        return None  # the loaded-scene guard will reject encoded text
    for _, line, section, quoted in _scene_lines(raw):
        if line is None:
            return None
        if section:
            if link:
                bare.append(link)
                if fields:
                    overrides[(link['name'], link['parent'], link['id'])] = tuple(fields)
            link = _BARE_LINK.fullmatch(line)
            fields = []
            ports = set()
            if section == b'ext_resource':
                ref = _EXT.fullmatch(line)
                if not ref or ref['id'] in resources:
                    return None
                resources[ref['id']] = (line, ref)
                continue
            if section == b'node':
                if parent := _PARENT.search(line):
                    required_names.update(parent[1].split(b'/'))
                if declared := _NODE_PORTS.search(line):
                    ports = set(_STRINGS.findall(declared[1]))
            elif section in (b'connection', b'editable'):
                for value in _STRINGS.findall(line):
                    required_names.update(value.split(b'/'))
        else:
            field = OVERRIDE.fullmatch(line) if not quoted else None
            if link and field and field[1] not in {name for name, _ in fields}:
                fields.append((field[1], field[2]))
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
    if link:
        bare.append(link)
        if fields:
            overrides[(link['name'], link['parent'], link['id'])] = tuple(fields)
    return resources, uses, bare, required_names, overrides


def saved_links(action, raw):
    """Select saved declarations that are only used as untouched, simple instances."""
    operations = action['operations']
    if b'type="PackedScene"' not in raw or any(op['op'] == 'reparent_node' for op in operations):
        return {}
    if (scan := _scan_saved_links(raw)) is None:
        return {}
    resources, uses, bare, required_names, overrides = scan
    local = local_resources(raw) if overrides else {}
    paths, ports = _operation_paths(operations)
    declarations = Counter(ref['path'] for _, ref in resources.values())
    nodes = {}
    for row in bare:
        name, parent = row['name'], row['parent']
        path = name if parent == b'.' else parent + b'/' + name
        fields = overrides.get((name, parent, row['id']), ())
        if (name not in required_names and not _touches(path.decode('utf-8'), paths, ports)
                and all(key in local for _, key in fields)):
            nodes.setdefault(row['id'], set()).add((name, parent, row['unique_id']))
    return {line: SavedLink(ref['path'][6:].decode('utf-8'), ref['uid_value'] or b'', frozenset(nodes.get(key, ())),
                           tuple((name, parent, fields) for (name, parent, resource), fields in overrides.items()
                                 if resource == key))
            for key, (line, ref) in resources.items()
            if ref['type'] == b'PackedScene' and ref['path'].startswith(b'res://') and ref['path'].lower().endswith(b'.tscn')
            and declarations[ref['path']] == 1 and len(nodes.get(key, ())) == uses[key]}


def check_saved_links(raw, originals, original_raw=b''):
    """The engine must retain each original bare node and its exact link identity."""
    scan = _scan_saved_links(raw, check_uses=False)
    if scan is None:
        raise AppError('conflict', 'Godot изменил формат сохранённых PackedScene-ссылок')
    resources, _, bare, _, overrides = scan
    actual = {(row['name'], row['parent'], ref['path'], ref['uid_value'] or b''): row['unique_id']
              for row in bare if row['id'] in resources
              for _, ref in (resources[row['id']],) if ref['type'] == b'PackedScene'}
    for original in originals:
        uri = b'res://' + original.path.encode('utf-8')
        for name, parent, unique_id in original.nodes:
            expected = (name, parent, uri, original.uid)
            if expected not in actual or (unique_id is not None and actual[expected] != unique_id):
                raise AppError('conflict', 'Godot не сохранил исходную PackedScene-ссылку: ' + uri.decode('utf-8'))
        if original.overrides:
            saved = {(name, parent): fields for (name, parent, key), fields in overrides.items()
                     if key in resources and resources[key][1]['path'] == uri}
            check_resources(original_raw, raw, {(name, parent): fields for name, parent, fields in original.overrides}, saved)


def check_reference_asset(rel, raw):
    """Only path-bearing text references can guard a non-loaded dependency."""
    if b'\\' in raw:
        raise AppError('denied', 'Экранированная ссылка не изолирована: res://' + rel)
    if any(line.lstrip().startswith(b'[ext_resource') and not _EXT.fullmatch(line) for line in raw.splitlines()):
        raise AppError('denied', 'Неканоническая ссылка на ресурс: res://' + rel,
                       hint='Для существующей зависимости нужен явный path, а не один UID.')


def _uid_field(uid):
    return b' uid="' + uid + b'"' if uid else b''


def _root_slot(raw):
    head = root_line = b''
    refs, scripts = {}, []
    for _, line, section, quoted in _scene_lines(raw.removeprefix(b'\xef\xbb\xbf')):
        if line is None:
            return b'', b'', {}, []
        if not head:
            head = line
        if section and root_line:
            break
        if section == b'node':
            root_line = line
        elif section == b'ext_resource' and (ref := _EXT.fullmatch(line)):
            key = ref['id']
            refs[key] = ref if key not in refs else None
        elif root_line and not quoted and _SCRIPT_KEY.match(line):
            scripts.append(line)
    return head, root_line, refs, scripts


def placeholder(rel, raw, *, scripted=False):
    """Project the native root. Return an optional script identity as data, not code."""
    head, root_line, refs, scripts = _root_slot(raw)
    root = _ROOT.fullmatch(root_line)
    fields = root['fields'] if root else b''
    node_type, instance = _TYPE.search(fields), _INSTANCE.search(fields)
    inherited = instance and (base := refs.get(instance[1])) and base['type'] == b'PackedScene' \
        and base['path'].lower().endswith(b'.tscn')
    if (not _HEADER.fullmatch(head) or not root or re.search(rb'(?<!\S)parent[ \t]*=', fields)
            or not (node_type or inherited) or (node_type and instance)):
        raise AppError('invalid_input', 'Некорректный корень PackedScene: res://' + rel)
    uid = match[1] if (match := _UID.search(head)) else b''
    kind = node_type[1] if node_type else b'Node'
    scene = b'[gd_scene format=3' + _uid_field(uid) + b']\n\n[node name="Reference" type="' + kind + b'"]\n'
    script_path = ''
    if node_type and len(scripts) == 1 and (slot := ASSIGN.fullmatch(scripts[0])) and (ref := refs.get(slot[1])):
        if ref['type'] in (b'Script', b'GDScript') and ref['path'].startswith(b'res://') and ref['path'].endswith(b'.gd'):
            script_path = ref['path'].decode('utf-8')
    if scripted:
        if not script_path:
            raise AppError('denied', 'Не подтверждён скриптовый слот локального Resource: res://' + rel)
        scene = (b'[gd_scene format=3' + _uid_field(uid) + b']\n\n'
                 b'[ext_resource type="Script" path="' + script_path.encode('utf-8') + b'" id="slot"]\n\n'
                 b'[node name="Reference" type="' + kind + b'"]\nscript = ExtResource("slot")\n')
    return scene, uid, script_path, kind.decode('ascii')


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
