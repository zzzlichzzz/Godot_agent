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


def guard_csharp_action(action):
    """Reject explicit C# transfers and symbol locators before project reads."""
    pairs = transfer_pairs(action)
    for old, new in pairs:
        guard_csharp_transfer(old, new, ())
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
        raise AppError("invalid_input", "Перенос C# временно недоступен: ссылки не "
                       "синхронизируются автоматически.")
