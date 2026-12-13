"""ADR-0146: prove PackedScene root identities from the captured graph, without IO."""
import re
from pathlib import PurePosixPath
from typing import NamedTuple

from python.kernel.errors import AppError
from .overlay_links import _EXT, _INHERITED, _ROOT, _scene_lines, _uid_field
from .overlay_scripts import ASSIGN


_HEADER = re.compile(rb'\[gd_scene(?:[ \t]+[^\[\]\r\n]*)?\]')
_UID = re.compile(rb'(?<!\S)uid="(uid://[a-z0-9]{1,32})"(?=[ \t\]])')
_TYPE = re.compile(rb'[ \t]+type="([A-Za-z_]\w*)"(?=\s|$)')
_SCRIPT_KEY = re.compile(rb'^(?:script|"script")(?=[ \t=]|$)')
_PROPERTY = re.compile(rb'([A-Za-z_]\w*) = .+')
_CHILD = re.compile(rb'\[node name="([^./:"%@\\]+)" type="([A-Za-z_]\w*)" parent="\."'
                    rb'(?: index="([0-9]+)")?(?: unique_id=([0-9]+))?\]')


class _Root(NamedTuple):
    uid: bytes
    kind: bytes
    base: str
    base_uid: bytes
    script: str


def _root(rel, raw, scalar_names):
    head = root_line = b''
    refs, scripts = {}, []
    for _, line, section, quoted in _scene_lines(raw.removeprefix(b'\xef\xbb\xbf')):
        if line is None:
            raise AppError('invalid_input', 'Незакрытая строка в корне PackedScene: res://' + rel)
        if not head:
            head = line
        if section and root_line:
            break
        if section == b'node':
            root_line = line
        elif section == b'ext_resource':
            ref = _EXT.fullmatch(line)
            if not ref or ref['id'] in refs:
                raise AppError('invalid_input', 'Неоднозначная ссылка PackedScene: res://' + rel)
            refs[ref['id']] = ref
        elif root_line:
            if not quoted and _SCRIPT_KEY.match(line):
                scripts.append(line)
            elif scalar_names:
                # A base can override a scalar's script default. Local resources
                # instead have their own identity and a separate roundtrip proof.
                field = _PROPERTY.fullmatch(line)
                if quoted or not field or field[1].decode('ascii') in scalar_names:
                    raise AppError('denied', 'Не подтверждён исходный default поля PackedScene: res://' + rel)
    root = _ROOT.fullmatch(root_line)
    fields = root['fields'] if root else b''
    uid = _UID.findall(head)
    if (not _HEADER.fullmatch(head) or len(uid) > 1 or not root
            or re.search(rb'(?<!\S)parent[ \t]*=', fields)
            or len(re.findall(rb'(?<!\S)(?:type|instance)[ \t]*=', fields)) != 1):
        raise AppError('invalid_input', 'Некорректный корень PackedScene: res://' + rel)
    uid = uid[0] if uid else b''
    if node_type := _TYPE.match(fields):
        script = ''
        if len(scripts) == 1 and (slot := ASSIGN.fullmatch(scripts[0])) and (ref := refs.get(slot[1])):
            if ref['type'] in (b'Script', b'GDScript') and ref['path'].startswith(b'res://') and ref['path'].endswith(b'.gd'):
                script = ref['path'].decode('utf-8')
        return _Root(uid, node_type[1], '', b'', script)
    inherited = _INHERITED.fullmatch(root_line)
    base = refs.get(inherited['id']) if inherited else None
    if not base or base['type'] != b'PackedScene' or not base['path'].lower().endswith(b'.tscn'):
        raise AppError('invalid_input', 'Не подтверждена базовая PackedScene: res://' + rel)
    path = base['path'].decode('utf-8')
    parent = path[6:] if path.startswith('res://') else (PurePosixPath(rel).parent / path).as_posix()
    # No script identity may be inferred through a local script override.
    return _Root(uid, b'', parent, base['uid_value'] or b'', None if scripts else '')


def placeholder(rel, captured, slots):
    """Only the outer link's UID is published, even for a multi-level base."""
    current, expected, seen = rel, b'', set()
    scalar_names = {name for name, (category, _) in slots.items() if category == 'scalar'}
    shadowed = False
    while True:
        if current in seen or current not in captured:
            raise AppError('invalid_input', 'Цикл или неизвестная база PackedScene: res://' + current)
        seen.add(current)
        root = _root(current, captured[current], scalar_names)
        if current == rel:
            uid = root.uid
        if expected and expected != root.uid:
            raise AppError('conflict', 'UID базовой PackedScene не совпадает с источником: res://' + current)
        if root.kind:
            break
        shadowed |= root.script is None
        current, expected = root.base, root.base_uid
    script = '' if shadowed else root.script
    scene = b'[gd_scene format=3' + _uid_field(uid) + b']\n\n'
    if slots:
        if not script or script[6:] not in captured:
            raise AppError('denied', 'Не подтверждён скрипт сохранённых полей: res://' + rel)
        scene += b'[ext_resource type="Script" path="' + script.encode('utf-8') + b'" id="slot"]\n\n'
    scene += b'[node name="Reference" type="' + root.kind + b'"]\n'
    if slots:
        scene += b'script = ExtResource("slot")\n'
    return scene, uid, script, root.kind.decode('ascii')


def _children(raw, *, derived, offset=0):
    """A deliberately small layout: no nested instances, internal paths or editable children."""
    result = {}
    root = False
    for _, line, section, quoted in _scene_lines(raw):
        if line is None or quoted or section in (b'connection', b'editable', b'sub_resource'):
            raise AppError('denied', 'Не подтверждена структура наследуемой сцены.')
        if not root:
            if section == b'node':
                root = True
                if derived and not _INHERITED.fullmatch(line):
                    raise AppError('denied', 'Не подтверждён унаследованный корень.')
                if not derived and (not (header := _ROOT.fullmatch(line)) or not _TYPE.match(header['fields'])):
                    raise AppError('denied', 'Нужна базовая сцена с явным типом корня.')
            elif section not in (b'gd_scene', b'ext_resource'):
                raise AppError('denied', 'Не подтверждена шапка наследуемой сцены.')
            continue
        if not section and not result:
            continue  # root properties are checked separately against the declared slots
        child = _CHILD.fullmatch(line)
        if not child or child[1] in result or (child[3] and child[3] != str(offset + len(result)).encode('ascii')):
            raise AppError('denied', 'Не подтверждены имена и порядок прямых детей наследуемой сцены.')
        result[child[1]] = (child[2], child[4])
    if not root:
        raise AppError('denied', 'Нет корня наследуемой сцены.')
    return result


def project_children(base, target, operations):
    """Reproduce the inherited name/index space, never the original child contents."""
    children = _children(base, derived=False)
    local = _children(target, derived=True, offset=len(children))
    if children.keys() & local.keys():
        raise AppError('denied', 'Локальный узел перекрывает унаследованный.')
    for op in operations:
        name = op['name'].encode('utf-8')
        if name in children or name in local:
            raise AppError('invalid_input', 'Узел уже существует: ' + op['name'])
        local[name] = (op['type'].encode('ascii'), None)
    layout = b''.join(b'[node name="' + name + b'" type="Node" parent="."]\n' for name in children)
    return layout, (len(children), local)


def check_children(raw, layout):
    offset, expected = layout
    try:
        actual = _children(raw, derived=True, offset=offset)
    except AppError:
        raise AppError('conflict', 'Godot изменил структуру наследуемой сцены.') from None
    if list(actual) != list(expected) or any(
            actual[name][0] != kind or (unique and actual[name][1] != unique)
            for name, (kind, unique) in expected.items()):
        raise AppError('conflict', 'Godot изменил прямых детей наследуемой сцены.')
