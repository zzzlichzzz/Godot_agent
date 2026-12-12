"""Closed native export declarations and inert Resource-default witnesses (ADR-0142)."""
from dataclasses import dataclass
import json
import re

from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel


IDENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,127}\Z')
PRELOAD = re.compile(r'"res://([^"\\\r\n]+\.tres)"\Z')
HEADER = re.compile(rb'\[gd_resource type="([A-Za-z_][A-Za-z0-9_]*)"(?: load_steps=[0-9]+)?'
                    rb' format=3(?: uid="(uid://[a-z0-9]{1,32})")?\]')
REASONS = {
    'interface': 'неподдерживаемая форма интерфейса',
    'syntax': 'неоднозначная структура скрипта',
    'native_base': 'не подтверждён прямой native extends',
    'tool': '@tool нельзя загружать для структурной подготовки',
    'annotation': 'неподдерживаемая export-аннотация',
    'export': 'неподдерживаемое объявление export или accessor',
    'export_type': 'не подтверждён native Node/Resource тип',
    'export_default': 'неподдерживаемый default: нужен закрытый literal, null или native Resource preload',
    'declaration': 'неоднозначное или затенённое объявление',
    'resource_default': 'не подтверждён совместимый native Resource без скрипта',
}


def refused(reason='interface', declaration=None, line=None):
    reason = reason if reason in REASONS else 'interface'
    details = {'isolation_reason': reason}
    if isinstance(declaration, str) and IDENT.fullmatch(declaration): details['declaration'] = declaration
    if type(line) is int and 1 <= line <= 1000000: details['line'] = line
    raise AppError('denied', 'Скрипт требует неподдерживаемый интерфейс изоляции: '+REASONS[reason]+'.',
                   hint='Используйте инертный поддерживаемый интерфейс; исходный код при подготовке не исполняется.',
                   details=details)


def inherits(kind, base, classes):
    seen = set()
    while isinstance(kind, str) and kind in classes and kind not in seen:
        if kind == base: return True
        seen.add(kind)
        record = classes[kind]
        kind = record.get('inherits') if isinstance(record, dict) else None
    return False


@dataclass(frozen=True)
class NativeExport:
    name: str
    kind: str
    path: str | None
    line: int


def native_export(tail, declaration):
    """Accept a typed slot or one canonical path, never an executable expression."""
    name, line = declaration['name'], declaration['line']
    values = [token['value'] for token in tail]
    if (len(tail) < 2 or values[0] != ':' or tail[1]['kind'] != 'identifier'
            or not IDENT.fullmatch(values[1])):
        refused('export', name, line)
    path = None
    if values[2:] not in ([], ['=', 'null']):
        if (len(tail) != 7 or values[2:5] != ['=', 'preload', '('] or values[6] != ')'
                or tail[5]['kind'] != 'string' or not (match := PRELOAD.fullmatch(values[5]))):
            refused('export_default', name, line)
        path = match[1]
        if normalize_rel(path) != path or ':' in path:
            refused('export_default', name, line)
    return NativeExport(name, values[1], path, line)


def default_resource(member, raw, classes):
    """Prove only the root's native identity; none of its body is emitted."""
    lines = [line.strip() for line in raw.removeprefix(b'\xef\xbb\xbf').splitlines()
             if line.strip() and not line.lstrip().startswith(b';')]
    head = HEADER.fullmatch(lines[0]) if lines else None
    if (not head or lines.count(b'[resource]') != 1
            or any(re.match(rb'(?:script|"script")\s*=', line) for line in lines)
            or any(re.match(rb'\[ext_resource\s+type="(?:Script|GDScript)"', line) for line in lines)):
        refused('resource_default', member.name, member.line)
    kind = head[1].decode('ascii')
    if not inherits(kind, member.kind, classes) or inherits(kind, 'Script', classes):
        refused('resource_default', member.name, member.line)
    uid = b' uid="'+head[2]+b'"' if head[2] else b''
    return b'[gd_resource type="'+head[1]+b'" format=3'+uid+b']\n\n[resource]\n'


def render_native(member, base, classes):
    node = inherits(base, 'Node', classes)
    resource = inherits(base, 'Resource', classes) and not inherits(base, 'Script', classes)
    if not node and not resource:
        refused('export_type', member.name, member.line)
    if member.path is not None and (not resource or base != member.kind):
        refused('export_type', member.name, member.line)
    value = 'null' if member.path is None else 'preload('+json.dumps('res://'+member.path, ensure_ascii=True)+')'
    return '@export var '+member.name+': '+base+' = '+value
