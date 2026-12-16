"""Closed Resource and scalar witnesses for untouched links (ADR-0141/0146)."""
import math
import re
from typing import NamedTuple

from python.kernel.errors import AppError


OVERRIDE = re.compile(rb'([A-Za-z_]\w*) = SubResource\("([A-Za-z0-9_]+)"\)')
_SCALAR = re.compile(rb'([A-Za-z_]\w*) = (true|false|-?(?:0|[1-9][0-9]{0,18})(?:\.[0-9]{1,24})?(?:[eE][+-]?[0-9]{1,3})?)')
_SUB = re.compile(rb'\[sub_resource type="([A-Za-z_]\w*)" id="([A-Za-z0-9_]+)"\]')
_EXT = re.compile(rb'\[ext_resource type="([A-Za-z_]\w*)"(?: uid="uid://[a-z0-9]+")? '
                  rb'path="(res://[^"\\\r\n]+)" id="([A-Za-z0-9_]+)"\]')
_FIELD = re.compile(rb'([A-Za-z_][A-Za-z0-9_/]*) = (.+)')
_USE = re.compile(rb'ExtResource\("([A-Za-z0-9_]+)"\)')


class ResourceState(NamedTuple):
    kind: bytes
    fields: dict


class Scalar(NamedTuple):
    kind: str
    literal: bytes


def scalar_override(line):
    match = _SCALAR.fullmatch(line)
    if not match: return None
    name, value = match.groups()
    if value in (b'true', b'false'):
        kind = 'bool'
    elif b'.' in value or b'e' in value.lower():
        if not math.isfinite(float(value)): return None
        kind = 'float'
    else:
        if not -(2**63) <= int(value) < 2**63: return None
        kind = 'int'
    return name, Scalar(kind, value)


def saved_slots(link, resources):
    slots = {}
    for _, _, fields in link.overrides:
        for field, key in fields:
            name = field.decode('ascii')
            slot = ('scalar', key.kind) if isinstance(key, Scalar) else ('resource', resources[key].kind.decode('ascii'))
            if name in slots and slots[name] != slot:
                raise AppError('denied', 'Неоднозначный тип сохранённого поля: ' + name)
            slots[name] = slot
    return slots


def local_resources(raw):
    """Recognize only one-line, non-scripted, non-nested local resource values."""
    refs, blocks, current = {}, {}, None
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith(b';'):
            continue
        if line.startswith(b'['):
            current = None
            if match := _EXT.fullmatch(line):
                if match[3] in refs: return {}
                refs[match[3]] = (match[1], match[2])
            elif match := _SUB.fullmatch(line):
                if match[2] in blocks: return {}
                current = match[2]
                blocks[current] = (match[1], [])
        elif current is not None:
            blocks[current][1].append(line)
    result = {}
    for key, (kind, lines) in blocks.items():
        fields = {}
        for line in lines:
            match = _FIELD.fullmatch(line)
            if (not match or match[1] in fields or b'script' in line.lower() or b'\\' in line
                    or b'SubResource' in line or line.count(b'"') % 2):
                break
            value = match[2]
            uses = list(_USE.finditer(value))
            if value.count(b'ExtResource') != len(uses) or any(use[1] not in refs for use in uses):
                break
            # Paths and native types, not serializer-assigned ExtResource ids.
            value = _USE.sub(lambda use: repr(refs[use[1]]).encode('ascii'), value)
            fields[match[1]] = value
        else:
            result[key] = ResourceState(kind, fields)
    return result


def check_overrides(original_raw, raw, expected, actual):
    before, after = local_resources(original_raw), local_resources(raw)
    for identity, fields in expected.items():
        saved = dict(actual.get(identity, ()))
        if len(saved) != len(fields):
            raise AppError('conflict', 'Godot изменил переопределения сохранённого PackedScene.')
        for name, key in fields:
            if isinstance(key, Scalar):
                if saved.get(name) != key:
                    raise AppError('conflict', 'Godot изменил сохранённое поле: ' + name.decode('ascii'))
                continue
            source, result = before.get(key), after.get(saved.get(name))
            if (source is None or result is None or source.kind != result.kind
                    or any(result.fields.get(field) != value for field, value in source.fields.items())):
                raise AppError('conflict', 'Godot не сохранил локальный Resource: ' + name.decode('utf-8'))
