"""Explicit Windows text-stream input for six immutable atomic-save captures."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
from unittest.mock import patch

from tests.py.engine_cache.observations import CaptureInvocationError, ROOT


CORPUS = ROOT/'fixtures/corpus/engine-cache'
MANIFEST_SHA256 = '89d8d341a83892975f26d82e1b043d0b0257607784aa64413ffb23f4a5009ef4'
ATOMIC_INPUTS = {
    f'history-{number:03}-atomic-{exists}-{failure}': {
        'group': 'history', 'action': 'save', 'exists': exists,
        'failure': failure, 'storage': 'user',
    }
    for number, exists, failure in (
        (17, True, None), (18, True, 'fsync'), (19, True, 'replace'),
        (20, False, None), (21, False, 'fsync'), (22, False, 'replace'),
    )
}


def _same_json(left, right):
    try:
        return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)
    except (TypeError, ValueError):
        return False


def _validate(record, sandbox, *, inputs=None):
    inputs = ATOMIC_INPUTS if inputs is None else inputs
    identity = record.get('id')
    if identity not in inputs or not _same_json(record.get('input'), inputs[identity]):
        raise ValueError('unknown atomic journal capture/input')
    raw_manifest = (CORPUS/'manifest.json').read_bytes()
    if hashlib.sha256(raw_manifest).hexdigest() != MANIFEST_SHA256:
        raise ValueError('atomic journal manifest/source provenance changed')
    manifest = json.loads(raw_manifest)
    rows = [row for row in manifest['cases'] if row['id'] == identity]
    if len(rows) != 1 or rows[0]['file'] != f'cases/{identity}.json':
        raise ValueError('atomic journal manifest identity differs')
    row = rows[0]
    raw = (CORPUS/row['file']).read_bytes()
    measured = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                    LF=raw.count(b'\n'), CRLF=raw.count(b'\r\n'))
    if any(row[key] != value for key, value in measured.items()) or not _same_json(json.loads(raw), record):
        raise ValueError('atomic journal record provenance changed')
    sandbox = Path(sandbox).resolve()
    if sandbox == ROOT or ROOT in sandbox.parents or sandbox in ROOT.parents:
        raise ValueError('atomic journal capture requires a disposable sandbox')
    if os.path.lexists(sandbox):
        raise ValueError('atomic journal capture requires a new disposable sandbox')
    return sandbox


class _WindowsJournalText:
    def __init__(self, delegate, parent):
        self.delegate, self.parent, self.opens = delegate, parent, 0

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def fdopen(self, descriptor, mode, **kwargs):
        if self.opens or mode != 'w' or kwargs != {'encoding': 'utf-8'}:
            raise CaptureInvocationError('unexpected/repeated atomic journal text open')
        descriptor_stat = os.fstat(descriptor)
        matching = [path for path in self.parent.glob('.journal-*.tmp')
                    if not path.is_symlink() and stat.S_ISREG(path.stat().st_mode)
                    and os.path.samestat(descriptor_stat, path.stat())]
        if (not stat.S_ISREG(descriptor_stat.st_mode) or len(matching) != 1
                or self.parent.resolve() != self.parent):
            raise CaptureInvocationError('atomic journal descriptor is not its owned tempfile')
        self.opens += 1
        return self.delegate.fdopen(descriptor, mode, encoding='utf-8', newline='\r\n')


@contextmanager
def captured_atomic_journal(record, sandbox):
    """Change only text newline input, never serialization, answers or effects."""
    sandbox = _validate(record, sandbox)
    frozen_input = json.loads(json.dumps(record['input']))
    from tests.py.engine_cache import history_operations
    original = history_operations.run_history
    calls = []

    def run(storage, project, case):
        if calls or Path(project) != sandbox/'project' or not _same_json(case, frozen_input):
            raise CaptureInvocationError('unexpected/repeated atomic journal invocation')
        calls.append(True)
        view = _WindowsJournalText(storage.os, sandbox/'user/agent_history')
        with patch.object(storage, 'os', view):
            result = original(storage, project, case)
        if view.opens != 1:
            raise CaptureInvocationError('atomic journal capture did not open its tempfile')
        return result

    with patch.object(history_operations, 'run_history', run):
        yield
    if len(calls) != 1:
        raise CaptureInvocationError('atomic journal capture was not invoked')
