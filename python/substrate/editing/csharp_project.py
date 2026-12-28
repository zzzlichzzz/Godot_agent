"""Closed Godot.NET.Sdk model on the materialized view only (ADR-0155)."""
import hashlib
import os
from pathlib import Path
import re
from xml.etree import ElementTree

from python.kernel.csharp_transfer import BUILD_BARRIERS
from python.kernel.errors import AppError


def _reject(reason):
    raise AppError('invalid_input', 'C#: нельзя проверить состав сборки MSBuild и привязку класса. ' + reason,
                   hint='Проверьте .csproj, наследуемые правила, все части partial и ссылки на тип. '
                        'Агент не меняет настройки сборки.')


def _xml(path):
    raw = path.read_bytes()
    if len(raw) > 32768 or b'<!' in raw or b'<?' in raw or b'&' in raw or b'\0' in raw:
        _reject('Ожидается простой XML проекта без директив.')
    try:
        tree = ElementTree.fromstring(raw.decode('utf-8-sig'))
    except (ValueError, ElementTree.ParseError):
        _reject('Не удалось прочитать XML проекта.')
    if tree.tag != 'Project' or any((el.tail or '').strip() for el in tree.iter()):
        _reject('Неизвестный формат проекта.')
    return tree


def _configuration(root, names):
    projects = [p for p in names if p.lower().endswith('.csproj')]
    if (len(projects) != 1 or not re.fullmatch(r'[\w.-]+\.csproj', projects[0])
            or not all(name in names for name in BUILD_BARRIERS)):
        _reject('Нужны один корневой .csproj и пустые локальные ' + ', '.join(BUILD_BARRIERS) + '.')
    for name in BUILD_BARRIERS:
        barrier = _xml(root / name)
        if barrier.attrib or len(barrier) or (barrier.text or '').strip():
            _reject('В ' + name + ' есть дополнительные правила.')
    project = _xml(root / projects[0])
    if project.attrib != {'Sdk': 'Godot.NET.Sdk/4.8.0'} or (project.text or '').strip():
        _reject('Поддерживается Godot.NET.Sdk/4.8.0.')
    properties = {}
    exclude_addons = False
    for group in project:
        if group.attrib or (group.text or '').strip():
            _reject('Неизвестные условия сборки.')
        if group.tag == 'PropertyGroup':
            for node in group:
                if len(node) or node.attrib or node.tag in properties:
                    _reject('Неизвестные свойства сборки.')
                properties[node.tag] = (node.text or '').strip()
        elif (group.tag == 'ItemGroup' and len(group) == 1 and group[0].tag == 'Compile'
              and group[0].attrib == {'Remove': 'addons/**/*.cs'} and not len(group[0])
              and not (group[0].text or '').strip() and not exclude_addons):
            exclude_addons = True
        else:
            _reject('Обнаружены дополнительные правила или импорты.')
    audit = properties.pop('NuGetAudit', 'true')
    if audit not in ('true', 'false') or properties != {'TargetFramework': 'net10.0', 'EnableDynamicLoading': 'true'}:
        _reject('Ожидаются net10.0 и EnableDynamicLoading=true без дополнительных настроек.')
    return exclude_addons


def _require_regular(path):
    parts = path.split('/')
    if (not path.endswith('.cs') or not re.fullmatch(r'[\w./ -]+', path)
            or any(part.startswith('.') or part.strip(' .') != part or not part
                   or part.casefold() in {'bin', 'obj', 'addons', 'node_modules', '__pycache__'} for part in parts)):
        _reject('Путь C# может быть исключён из сборки.')


def _incomplete(_error):
    _reject('Обход снимка не завершён.')


def _check_spelling(hashes):
    if len({p.rstrip('/').casefold() for p in hashes}) != len(hashes):
        _reject('Пути различаются только регистром или файл совпадает с именем каталога.')


def _snapshot(root, omitted):
    if omitted is None:
        _reject('Для переноса нужен полный снимок Godot.')
    root = Path(root)
    hashes = {}
    for folder, dirs, files in os.walk(root, onerror=_incomplete):
        # Include even empty parents: Windows can resolve Moved/Hero.cs as moved/Hero.cs.
        for name in dirs:
            hashes[(Path(folder) / name).relative_to(root).as_posix() + '/'] = b''
        for name in files:
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            raw = path.read_bytes()
            hashes[rel] = hashlib.sha256(raw).digest()
            lower = rel.lower()
            if lower.endswith('.cs'):
                _require_regular(rel)
            if (lower.endswith(('.props', '.targets', '.csproj.user', '.rsp', '.slnx.user'))
                    and rel not in BUILD_BARRIERS) or lower == 'global.json':
                _reject('Есть дополнительные файлы конфигурации сборки.')
            if lower.endswith(('.gd', '.tscn', '.tres', '.gdshader', '.gdshaderinc', '.godot')):
                if len(raw) > 5 * 1024 * 1024 or any(p in ('.import', 'addons') for p in path.relative_to(root).parts[:-1]):
                    _reject('Невозможно полностью проверить пути Godot.')
                try:
                    raw.decode('utf-8-sig')
                except UnicodeDecodeError:
                    _reject('Для проверки путей Godot требуется UTF-8.')
            if lower.endswith(('.scn', '.res')):
                _reject('Бинарные сцены и ресурсы могут содержать непроверенные ссылки.')
    excluded = {'.godot', '.git', '.agent_history'}
    if _configuration(root, hashes):
        excluded.add('addons')
    if omitted - excluded:
        _reject('Снимок содержит ссылки или закрытые каталоги с неизвестным составом.')
    _check_spelling(hashes)
    return hashes


def _digest(hashes):
    result = hashlib.sha256()
    for path, value in sorted(hashes.items()):
        result.update(path.encode('utf-8') + b'\0' + value)
    return result.hexdigest()


def inspect(root, omitted, moves, sources):
    hashes = _snapshot(root, omitted)
    if {p[6:] for p in sources} != {p for p in hashes if p.endswith('.cs')}:
        _reject('Не все исходники доступны анализатору.')
    folded = {name.casefold() for name in hashes}
    for old, new in moves.items():
        if old not in sources:
            _reject('Исходный путь отсутствует в сборке.')
        _require_regular(new[6:])
        for path in (old, new):
            for folder in Path(path[6:]).parents:
                if (folder / '.gdignore').as_posix().casefold() in folded or (
                        folder != Path('.') and (folder / 'project.godot').as_posix().casefold() in folded):
                    _reject('Путь скрипта находится вне области импорта Godot.')
        if new[6:].casefold() in folded or (new[6:] + '.uid').casefold() in folded:
            _reject('Целевой файл или его .uid уже существуют.')
    return hashes


def proof(hashes, moves, files, directory):
    """Predict the actual post-state, including the implicit UID companions."""
    before = _digest(hashes)
    folded = {p.rstrip('/').casefold() for p in hashes}
    for row in files:
        path = row['path'][6:]
        dest = row.get('dest', row['path'])[6:]
        if hashes.pop(path, None) != hashlib.sha256(row['before_bytes']).digest():
            _reject('Предпросмотр не совпал со снимком.')
        if dest in hashes:
            _reject('Целевой путь занят.')
        # The executor creates missing parents and leaves original directories in place.
        for parent in Path(dest).parents:
            if parent != Path('.'):
                hashes[parent.as_posix() + '/'] = b''
        hashes[dest] = hashlib.sha256(row['after_bytes']).digest()
        if path != dest and path.casefold() + '.uid' in folded:
            if path + '.uid' not in hashes:
                _reject('Не удалось подтвердить точное имя файла .uid.')
            if dest + '.uid' in hashes:
                _reject('Целевой .uid уже существует.')
            hashes[dest + '.uid'] = hashes.pop(path + '.uid')
    if directory and any(not p.endswith('/') and p.startswith(directory[0][6:] + '/') for p in hashes):
        _reject('В исходном каталоге остались неперенесённые файлы.')
    _check_spelling(hashes)
    return dict(version='godot-csharp-1', moves=moves, before=before, after=_digest(hashes))


def verify_snapshot(root, omitted, expected):
    if _digest(_snapshot(root, omitted)) != expected:
        raise AppError('stale_plan', 'После предпросмотра изменились входные файлы переноса C#.')
