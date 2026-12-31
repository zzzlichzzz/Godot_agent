"""Guards for C# script transfers and their journaled inverse effects."""
import base64
import hashlib
import re

from python.kernel.errors import AppError
from python.kernel.write_plan import canonical_json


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


def symbol_rename_queries(action):
    """Read-only analyzer requests for every symbol rename in a staged action."""
    fields = ('kind', 'old_name', 'new_name', 'declaration', 'mode', 'allow_unverified')
    for item in _symbol_actions(action):
        if _is_csharp_locator(item.get('declaration')):
            # C# declarations remain unsupported and retain their existing guard path.
            continue
        query = {key: item[key] for key in fields if key in item}
        query.setdefault('mode', 'strict')
        query.setdefault('allow_unverified', False)
        yield query


def rename_analysis_fingerprint(result):
    """Bind the complete usage/risk report to the prepared record, outside public steps."""
    import hashlib
    return hashlib.sha256(canonical_json(result).encode('utf-8')).hexdigest()


def require_safe_rename_analysis(result, *, stale=False):
    """C# links are visible evidence, never GDScript rename effects."""
    if result.get('incomplete'):
        kind = 'stale_plan' if stale else 'conflict'
        raise AppError(kind, 'Переименование остановлено: видимый C#-исходник не удалось проверить полностью.',
                       details={'reason': 'csharp_incomplete'})
    rows = [item for item in result.get('usages', ())
            if str(item.get('path', '')).lower().endswith('.cs')]
    if rows:
        paths = sorted({item['path'] for item in rows})
        kind = 'stale_plan' if stale else 'conflict'
        raise AppError(kind, 'Переименование остановлено: найдено обращение из C#, '
                       'которое этот план не может проверить или изменить автоматически.',
                       details={'reason': 'csharp_reference', 'paths': paths})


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


def reference_rename(action):
    return (isinstance(action, dict) and action.get('action') == 'rename_file'
            and action.get('update_references', True) is True)


def guard_csharp_action(action, *, inspect_project=False):
    """Only the standalone reference-aware preparer can defer to project evidence."""
    pairs = transfer_pairs(action)
    for old, new in pairs:
        if inspect_project and reference_rename(action) and old.endswith('.cs') and new.endswith('.cs'):
            continue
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


def involves_csharp(old, new, files):
    values = (_rel(old), _rel(new))
    roots = tuple(path.rstrip('/').casefold() + '/' for path in values if path)
    candidates = (_rel(path) for path in files)
    return any(path.casefold().endswith('.cs') for path in values) or any(
        path.casefold().endswith('.cs') and path.casefold().startswith(roots) for path in candidates
    )


def guard_csharp_transfer(old, new, files):
    if involves_csharp(old, new, files):
        raise AppError(
            'invalid_input',
            'Для переноса C# нужно проверить состав сборки MSBuild и связь имени файла с классом.',
            hint='Используйте rename_file с обновлением ссылок. Для проверки нужны один корневой .csproj '
                 'и локальные Directory.Build.props, Directory.Build.targets, Directory.Packages.props. '
                 'Проверьте все объявления partial и ссылки на тип.',
        )


BUILD_BARRIERS = ('Directory.Build.props', 'Directory.Build.targets', 'Directory.Packages.props')


def transfer_pre_read(action):
    """Reject missing build evidence before reading any bytes of a C# transfer."""
    transfers = guard_csharp_action(action, inspect_project=True)

    def check(files):
        for old, new in transfers:
            if (reference_rename(action) and all(name in files for name in BUILD_BARRIERS)
                    and sum('/' not in f and f.endswith('.csproj') for f in files) == 1):
                continue
            guard_csharp_transfer(old, new, files)

    return check if transfers else None


def script_proof(plan):
    for item in plan.get('steps', ()):
        if item.get('op') != 'move':
            continue
        proof = (item.get('payload') or {}).get('csharp_sources')
        if isinstance(proof, dict) and proof.get('version') == 'godot-csharp-1':
            pairs = proof.get('moves')
            scripts = {s['target']: s['payload']['dest'] for s in plan['steps'] if s.get('op') == 'move'
                       and involves_csharp(s['target'], s['payload']['dest'], ())}
            if (not isinstance(pairs, dict) or not pairs or
                    pairs != scripts or
                    not all(isinstance(p, str) and p.startswith('res://') and p.endswith('.cs')
                            for pair in pairs.items() for p in pair) or
                    not all(re.fullmatch('[0-9a-f]{64}', str(proof.get(key))) for key in ('before', 'after'))):
                raise AppError('conflict', 'Повреждены данные проверки переноса C#.')
            return proof
        break
    return None


def verified_transfer(plan, step):
    """The planner binds an exact pair to its snapshot, never a general bypass."""
    proof = script_proof(plan)
    return bool(proof and step['op'] == 'move' and not step['payload'].get('already_moved')
                and step['target'] in proof['moves'] and proof['moves'][step['target']] == step['payload']['dest'])


def rollback_proof(plan, receipts):
    """Check all committed effects in apply order, including dependent replacements."""
    proof = script_proof(plan)
    if not proof:
        return None
    try:
        for step, receipt in zip(plan['steps'], receipts, strict=True):
            if step['target'] != receipt['step_id'] or not receipt['undo_token']:
                raise ValueError
            if step['op'] == 'move':
                expected = step['expected_hash']
            elif step['op'] == 'replace_raw':
                expected = hashlib.sha256(base64.b64decode(step['payload']['bytes_b64'], validate=True)).hexdigest()
            elif step['op'] == 'mkdir':
                expected = receipt['undo_token']
            else:
                raise ValueError
            if expected != receipt['applied_hash']:
                raise ValueError
    except (KeyError, TypeError, ValueError):
        raise AppError('conflict', 'Квитанции переноса C# не совпадают с планом.') from None
    return proof
