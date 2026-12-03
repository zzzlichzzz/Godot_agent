"""Finite pinned Windows journal inputs, applied before serialization and IO."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from tests.py.engine_cache.journal_capture import _same_json, _validate, _WindowsJournalText
from tests.py.engine_cache.observations import CaptureInvocationError


STREAM_INPUTS = {
    f'history-{number:03}-reserved-{number-1}': dict(
        group='history', action='reserved', storage='user', **options)
    for number, options in (
        (30, {'wrong_hash': True}), (31, {'no_hash': True}),
        (32, {'missing_snapshot': True}),
        (35, {'absent': True, 'remove_created': True, 'no_hash': True}),
    )
}
STREAM_INPUTS['history-036-physical-parent-casing-rollback'] = dict(
    group='history', action='case_only', storage='user')
STREAM_INPUTS.update({
    f'history-{start+offset:03}-{kind}-{finish}': dict(
        group='history', action='sequence', kind=kind, finish=finish, storage='user')
    for start, kind in ((42, 'patch_file'), (49, 'create_file'), (56, 'move_file'), (63, 'batch'))
    for offset, finish in enumerate(('metadata', 'forget', 'prune'))
})
STREAM_INPUTS.update({
    'history-067-later-same-file-blocks-force': dict(group='history', action='sequence', finish='blocker'),
    'history-069-external-conflict-False': dict(group='history', action='sequence', finish='external', force=False),
})


def _specification(case):
    """Counts/names follow the fixed driver, not the observed answer."""
    finish = case.get('finish')
    opens = {'metadata': 2, 'forget': 3, 'prune': 8, 'blocker': 4, 'external': 2}.get(finish, 1)
    kind = case.get('kind', 'patch_file')
    if case['action'] in ('reserved', 'case_only'):
        names = [] if case.get('absent') else ['000000000001_0_before']
    elif kind == 'batch':
        names = ['000000000001_0_before', '000000000001_1_before']
    elif kind == 'patch_file':
        names = ['000000000001_before']
    else:
        names = []
    if finish == 'prune':
        names += [f'{number:012x}_before' for number in (2, 3, 4)]
    if finish == 'blocker':
        names += ['000000000002_before']
    return opens, frozenset(names)


class _SnapshotPaths:
    def __init__(self, delegate, parent, names):
        self.delegate, self.parent, self.names = delegate, str(parent), names
        self.created = set()

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def join(self, first, *rest):
        if first == 'snapshots':
            if len(rest) != 1 or rest[0] not in self.names:
                raise CaptureInvocationError('undeclared journal snapshot name')
            self.created.add(rest[0])
            return 'snapshots\\' + rest[0]
        if any(isinstance(part, str) and part.startswith('snapshots\\') for part in rest):
            if first != self.parent or len(rest) != 1 or rest[0][10:] not in self.names:
                raise CaptureInvocationError('foreign captured snapshot IO')
            return self.delegate.join(first, 'snapshots', rest[0][10:])
        return self.delegate.join(first, *rest)


class _JournalOS:
    def __init__(self, delegate, parent, opens, names):
        self.delegate, self.parent, self.limit = delegate, parent, opens
        self.path = _SnapshotPaths(delegate.path, parent, names)
        self.opens = 0

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def fdopen(self, descriptor, mode, **kwargs):
        if self.opens >= self.limit:
            raise CaptureInvocationError('repeated captured journal write')
        # Each genuine save has a fresh descriptor; retain the existing ownership guard.
        stream = _WindowsJournalText(self.delegate, self.parent).fdopen(descriptor, mode, **kwargs)
        self.opens += 1
        return stream


@contextmanager
def captured_history_stream(record, sandbox):
    sandbox = _validate(record, sandbox, inputs=STREAM_INPUTS)
    fixed = deepcopy(record['input'])
    opens, names = _specification(fixed)
    from tests.py.engine_cache import history_operations
    genuine, calls = history_operations.run_history, []

    def run(storage, project, case):
        if calls or Path(project) != sandbox/'project' or not _same_json(case, fixed):
            raise CaptureInvocationError('unexpected captured history invocation')
        calls.append(True)
        parent = sandbox/('user/agent_history' if fixed.get('storage') == 'user' else 'project/.agent_history')
        view = _JournalOS(storage.os, parent, opens, names)
        try:
            with patch.object(storage, 'os', view):
                return genuine(storage, project, case)
        finally:
            if view.opens != opens or view.path.created != names:
                raise CaptureInvocationError('captured history stream shape changed')

    with patch.object(history_operations, 'run_history', run):
        yield
    if len(calls) != 1:
        raise CaptureInvocationError('captured history was not invoked')
