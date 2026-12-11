"""Retry only a pre-effect busy refusal, never arbitrary IO errors after effects."""
import errno
import json

import pytest

from python.runtime import update_commands
from python.substrate.deployment.installation import InstallationBusy
from tests.py.security.test_addon_update_store import deployment, prepared, tree


@pytest.mark.parametrize('busy', [False, True])
def test_apply_retries_only_the_explicit_busy_refusal(deployment, monkeypatch, busy):
    addon, store, _ = deployment
    calls, phases = [], []
    original = update_commands.Progress

    class RecordingProgress(original):
        def __call__(self, phase, *args):
            phases.append(phase)
            return super().__call__(phase, *args)

    def apply(*args):
        calls.append(args)
        if busy and len(calls) > 1:
            return {'ok': True}
        error = InstallationBusy if busy else BlockingIOError
        raise error(errno.EAGAIN, 'test-owned busy or write failure')

    monkeypatch.setattr(update_commands, 'Progress', RecordingProgress)
    monkeypatch.setattr(update_commands.app, 'apply', apply)
    monkeypatch.setattr(update_commands.time, 'sleep', lambda *_: None)
    status = update_commands.main(['apply', '--addon', str(addon), '--job', str(store.job),
                                   '--digest', 'test-owned', '--approved'])
    result = json.loads((store.job / 'result.json').read_bytes())
    if busy:
        assert status == 0 and result == {'ok': True} and len(calls) == 2
        assert phases == ['waiting_for_editor', 'waiting_for_runtime', 'completed']
    else:
        assert status == 2 and result['kind'] == 'BlockingIOError' and len(calls) == 1
        assert phases == ['waiting_for_editor', 'failed']


@pytest.mark.parametrize('phase', ['all', 'installing', 'completed'])
def test_progress_io_failure_does_not_change_installation_result(deployment, monkeypatch, phase):
    addon, store, digest = prepared(deployment)
    before = tree(addon)
    original = update_commands.UpdateStore.save
    failures = []

    def save(self, name, value):
        if name == 'progress.json' and (phase == 'all' or value['phase'] == phase):
            failures.append(value['phase'])
            raise PermissionError('test-owned progress reader denies replacement')
        return original(self, name, value)

    monkeypatch.setattr(update_commands.UpdateStore, 'save', save)
    for operation in ('apply', 'rollback'):
        assert update_commands.main([operation, '--addon', str(addon), '--job', str(store.job),
                                     '--digest', digest, '--approved']) == 0
        assert json.loads((store.job / 'result.json').read_bytes())['ok']
    assert failures and tree(addon) == before and store.load('journal.json')['state'] == 'rolled_back'


def test_progress_io_failure_preserves_actual_failure_result(deployment, monkeypatch):
    addon, store, _ = deployment
    original = update_commands.UpdateStore.save

    def save(self, name, value):
        if name == 'progress.json':
            raise PermissionError('test-owned progress reader denies replacement')
        return original(self, name, value)

    monkeypatch.setattr(update_commands.UpdateStore, 'save', save)
    status = update_commands.main(['apply', '--addon', str(addon), '--job', str(store.job),
                                   '--digest', 'invalid-plan', '--approved'])
    result = json.loads((store.job / 'result.json').read_bytes())
    assert status == 2 and result['ok'] is False and result['kind'] == 'ValueError'
    assert store.load('journal.json') is None


def test_progress_io_failure_can_recover_without_weakening_validation(deployment):
    from python.runtime.update_progress import Progress

    _, store, _ = deployment
    original = store.save

    def fail(*_):
        raise PermissionError('test-owned temporary progress lock')

    store.save = fail
    progress = Progress(store, 'prepare')
    progress('connecting')
    store.save = original
    progress('downloading', 1, 2)
    assert json.loads((store.job / 'progress.json').read_bytes())['current'] == 1
    with pytest.raises(ValueError, match='Invalid update progress'):
        progress('invalid')
    with pytest.raises(ValueError, match='bounds'):
        progress('downloading', -1, 2)
