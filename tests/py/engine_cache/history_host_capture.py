"""Two proven physical inputs and two exact reversible native error carriers."""
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
from unittest.mock import patch

from tests.py.engine_cache.journal_capture import _same_json, _validate
from tests.py.engine_cache.storage_path_capture import _validate as validate_record
from tests.py.engine_cache.observations import CaptureInvocationError
from tests.py.project.security_input_capture import _physical_aliases


DUPLICATE_INPUTS = {
    'history-027-physical-duplicate-26': dict(group='history', action='duplicate', other='res://a.TXT'),
    'history-028-physical-duplicate-27': dict(group='history', action='duplicate', other='res://.\\a.txt'),
}
ALIASES = {'history-027-physical-duplicate-26': 'a.TXT',
           'history-028-physical-duplicate-27': 'a.txt'}
ERROR_IDS = ('history-015-directory', 'history-036-physical-parent-casing-rollback')


def _error(identity, dialect):
    if dialect not in ('posix', 'windows'):
        raise ValueError('unsupported history host error dialect')
    separator = '/' if dialect == 'posix' else '\\'
    if identity == ERROR_IDS[0]:
        path = '<sandbox>' + separator + separator.join(('project', '.agent_history', 'journal.json'))
        code, text, name = ((21, 'Is a directory', 'IsADirectoryError') if dialect == 'posix'
                            else (13, 'Permission denied', 'PermissionError'))
        # Exception filenames are repr-escaped before sandbox-prefix normalization.
        path = path.replace('\\', '\\\\')
        return dict(error=name, message=f"[Errno {code}] {text}: '{path}'", errno=code, winerror=None)
    path = '<sandbox>' + separator + separator.join(('project', 'res:', 'CaseDir'))
    return dict(error='FileNotFoundError', message='Каталог не найден: ' + path, errno=None, winerror=None)


def transport_history_error(record, observation, *, source_dialect, target_dialect):
    validate_record(record, identities=ERROR_IDS)
    source, target = (_error(record['id'], dialect) for dialect in (source_dialect, target_dialect))
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'}:
        raise ValueError('unexpected history host error observation')
    value = observation['result']
    if record['id'] == ERROR_IDS[0]:
        if not isinstance(value, dict) or set(value) != {'result', 'original', 'after', 'preserved'}:
            raise ValueError('unexpected history directory error carrier')
        value = value['result']
    if not _same_json(value, source):
        raise ValueError('unexpected history host error payload')
    result = deepcopy(observation)
    if record['id'] == ERROR_IDS[0]:
        result['result']['result'] = target
    else:
        result['result'] = target
    return result


@contextmanager
def captured_duplicate_input(record, sandbox):
    sandbox = _validate(record, sandbox, inputs=DUPLICATE_INPUTS)
    fixed = deepcopy(record['input'])
    from tests.py.engine_cache import history_operations
    genuine, calls = history_operations.run_history, []
    trace = []

    def invoke(storage, project, case):
        if calls or Path(project) != sandbox/'project' or not _same_json(case, fixed):
            raise CaptureInvocationError('unexpected duplicate input invocation')
        calls.append(True)
        with _physical_aliases(project, ((ALIASES[record['id']], 'A.txt'),), trace):
            # The genuine physical identity function, duplicate decision and error remain intact.
            if not os.path.samefile(storage._resolve_safe_path(str(project), fixed['other']), project/'A.txt'):
                raise CaptureInvocationError('duplicate capture lacks physical identity')
            return genuine(storage, project, case)

    with patch.object(history_operations, 'run_history', invoke):
        yield trace
    if len(calls) != 1:
        raise CaptureInvocationError('duplicate capture was not invoked')
