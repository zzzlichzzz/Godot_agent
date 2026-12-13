"""Canonical scene references to inert interfaces; no source script reaches Godot."""
import json
import re

from python.kernel.errors import AppError


EXT = re.compile(rb'^\s*\[ext_resource\s+type="(?:Script|GDScript)"(?:\s+uid="uid://[a-z0-9]+")?\s+path="(res://[^"\\\r\n]+\.gd)"\s+id="([A-Za-z0-9_]+)"\s*\]\s*$')
ASSIGN = re.compile(rb'^\s*script\s*=\s*ExtResource\("([A-Za-z0-9_]+)"\)\s*$')
CODE = re.compile(rb'(?i)script|\\')


def check_scene(rel, raw):
    """Keep the old conservative deny, except explicit full-scene script slots."""
    lines = raw.splitlines()
    valid = rel.endswith('.tscn') and re.match(rb'^\s*\[gd_scene\b', raw) and re.search(rb'(?m)^\[node\b', raw)
    scripts = {match[2] for line in lines if (match := EXT.fullmatch(line))} if valid else set()
    for number, line in enumerate(lines, 1):
        if valid and EXT.fullmatch(line): continue
        assignment = ASSIGN.fullmatch(line)
        if valid and assignment and assignment[1] in scripts: continue
        if CODE.search(line):
            if rel.lower().endswith('.tres') and (EXT.fullmatch(line) or assignment or
                    re.match(rb'^\s*\[gd_resource\b[^\]]*\sscript_class\s*=', line)):
                raise AppError('denied', 'Для предпросмотра нужна загрузка .tres со скриптом.',
                               hint='Проверьте ресурс в Godot. Изолированный предпросмотр не исполняет его скрипт.',
                               details=dict(isolation_reason='scripted_resource', source='res://' + rel, line=number))
            raise AppError('denied', 'Скриптовая или экранированная ссылка не изолирована: res://'+rel)


def inspect_scripts(captured, project_interface):
    scripts = {name: raw for name, raw in captured.items() if name.endswith('.gd')}
    if scripts and project_interface is None:
        raise AppError('unavailable', 'Не подключён безопасный анализатор интерфейса GDScript.')
    interfaces = {}
    for name, raw in scripts.items():
        try: interfaces[name] = project_interface(raw)
        except AppError as error: raise script_error(error, name) from None
    return interfaces


def script_error(error, name):
    if error.kind != 'denied': return error
    uri = 'res://' + name
    details = dict(error.details, script=uri)
    location = uri
    if 'line' in details: location += ':' + str(details['line'])
    if 'declaration' in details: location += ' (' + details['declaration'] + ')'
    return AppError(error.kind, error.message + ' Скрипт: ' + location, error.hint, details)


def native_classes(addon):
    # Only the shipped ClassDB snapshot, never a project's global-class or
    # editable per-project API cache, can authorize a native class identifier.
    try:
        cache = addon/'agent_api_cache/default_api_cache.json'
        if cache.stat().st_size > 16*1024*1024: raise ValueError()
        classes = json.loads(cache.read_bytes())['classes']
        if not isinstance(classes, dict): raise ValueError()
    except (OSError, ValueError, KeyError, TypeError):
        raise AppError('unavailable', 'Нет доверенного native ClassDB для изоляции скриптов.') from None
    return classes


def inputs(loaded, addon, interfaces, snapshot):
    if not interfaces: return loaded
    classes = native_classes(addon)
    type_bases = {}
    output = dict(loaded)
    identities = {name.casefold() for name in loaded}
    for name, interface in interfaces.items():
        try:
            output[name] = interface.render(classes, snapshot, type_bases)
            for path, raw in interface.resource_inputs(classes, snapshot).items():
                if path.casefold() in identities: continue  # The strict loaded path keeps its original bytes.
                if path in output and output[path] != raw:
                    raise AppError('denied', 'Неоднозначный инертный Resource default.')
                output[path] = raw
        except AppError as error: raise script_error(error, name) from None
    return output


def saved_interface(analyzer, snapshot, script, root_type, slots, addon):
    render = getattr(analyzer, 'saved_slots', None)
    if render is None:
        raise AppError('unavailable', 'Не подключён безопасный анализатор сохранённых полей.')
    try:
        return render(snapshot[script], root_type, slots, native_classes(addon))
    except AppError as error:
        raise script_error(error, script) from None


def without_surrogate_uids(raw):
    lines = raw.splitlines(keepends=True)
    return b''.join(re.sub(rb'\s+uid="uid://[a-z0-9]+"', b'', line, count=1)
                    if EXT.fullmatch(line.rstrip(b'\r\n')) else line for line in lines)
