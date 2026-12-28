"""Fail closed where C# references cannot yet be synchronized or edited safely."""
import re

from python.kernel.errors import AppError


def _rel(path):
    if not isinstance(path, str):
        return ''
    value = path.replace('\\', '/').strip()
    return value[6:] if value.casefold().startswith('res://') else value


def _locator_path(value):
    path = _rel(value)
    if not path:
        return ''
    return re.sub(r':[0-9]+(?::[0-9]+)?$', '', path)


def _is_csharp_locator(value):
    path = _rel(value).casefold()
    return _locator_path(value).casefold().endswith('.cs') or '.cs:' in path


def transfer_pairs(action):
    """Return declared file and directory transfers without inspecting project data."""
    if not isinstance(action, dict):
        return ()
    kind = action.get('action')
    if kind in ('move_file', 'rename_file'):
        old = action.get('path') or action.get('old_path')
        new = action.get('dest') or action.get('new_path')
        return ((old, new),) if isinstance(old, str) and isinstance(new, str) else ()
    if kind in ('transaction', 'plan'):
        operations = action.get('operations', action.get('steps', ()))
        if not isinstance(operations, (list, tuple)):
            return ()
        return tuple(pair for operation in operations for pair in transfer_pairs(operation))
    if kind == 'project_command':
        command = action.get('command')
        if isinstance(command, dict) and command.get('type') == 'atomic_files':
            return transfer_pairs({'action': 'transaction', 'operations': command.get('operations')})
    return ()


def _symbol_actions(action):
    if not isinstance(action, dict):
        return
    kind = action.get('action')
    if kind == 'rename_symbol':
        yield action
    elif kind in ('transaction', 'plan'):
        operations = action.get('operations', action.get('steps', ()))
        if isinstance(operations, (list, tuple)):
            for operation in operations:
                yield from _symbol_actions(operation)
    elif kind == 'project_command':
        command = action.get('command')
        if isinstance(command, dict) and command.get('type') == 'rename_symbol':
            yield dict(command, action='rename_symbol')
        elif isinstance(command, dict) and command.get('type') == 'atomic_files':
            yield from _symbol_actions({'action': 'transaction', 'operations': command.get('operations')})


def _scene_attachments(action):
    """Yield declared scene script attachments in a scene action or plan."""
    if not isinstance(action, dict):
        return
    kind = action.get('action')
    if kind in ('create_scene', 'edit_scene'):
        operations = action.get('operations', ())
        if isinstance(operations, (list, tuple)):
            for operation in operations:
                if isinstance(operation, dict) and operation.get('op') == 'attach_script':
                    yield operation.get('script')
    elif kind in ('transaction', 'plan'):
        operations = action.get('operations', action.get('steps', ()))
        if isinstance(operations, (list, tuple)):
            for operation in operations:
                yield from _scene_attachments(operation)
    elif kind == 'project_command':
        command = action.get('command')
        if isinstance(command, dict) and command.get('type') in ('create_scene', 'edit_scene'):
            yield from _scene_attachments(dict(command, action=command['type']))


def guard_csharp_action(action):
    """Reject C# transfers, symbol locators, and scene attachments before project reads."""
    pairs = transfer_pairs(action)
    for old, new in pairs:
        guard_csharp_transfer(old, new, ())
    for script in _scene_attachments(action):
        if _is_csharp_locator(script):
            raise AppError(
                'invalid_input',
                'Прикрепление C#-скриптов в сцене пока не поддерживается.',
                hint='`scene_ops` и `assistant_plan` пока принимают attach_script только для GDScript.',
                details={'reason': 'unsupported_language'},
            )
    for symbol_action in _symbol_actions(action):
        values = [symbol_action.get('declaration')]
        excluded = symbol_action.get('exclude', ())
        values.extend(excluded if isinstance(excluded, (list, tuple)) else (excluded,))
        if any(_is_csharp_locator(value) for value in values):
            raise AppError('invalid_input', 'Переименование пока поддерживает только GDScript; ссылки C# не проверяются.')
    return pairs


def guard_csharp_transfer(old, new, files):
    values = (_rel(old), _rel(new))
    roots = tuple(path.rstrip('/').casefold() + '/' for path in values if path)
    candidates = (_rel(path) for path in files)
    if any(path.casefold().endswith('.cs') for path in values) or any(
        path.casefold().endswith('.cs') and path.casefold().startswith(roots) for path in candidates
    ):
        raise AppError(
            'invalid_input',
            'Агент не переносит файлы C# и каталоги с ними. Он не может проверить, '
            'включит ли MSBuild файл по новому пути в сборку и совпадёт ли имя класса с именем файла.',
            hint='При переименовании проверьте все объявления partial и ссылки на тип. '
                 'Сверьте пути в сценах и коде, пересоберите проект и проверьте запуск узла в Godot .NET.',
        )


def transfer_pre_read(action):
    """Reject explicit transfers now and directory members before snapshot reads."""
    transfers = guard_csharp_action(action)

    def check(files):
        for old, new in transfers:
            guard_csharp_transfer(old, new, files)

    return check if transfers else None
