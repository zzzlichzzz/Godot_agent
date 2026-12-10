"""Retry only a pre-effect busy refusal, never arbitrary IO errors after effects."""
import errno
import json

import pytest

from python.runtime import update_commands
from python.substrate.deployment.installation import InstallationBusy
from tests.py.security.test_addon_update_store import deployment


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
