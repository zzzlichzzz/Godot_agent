"""Failed acceptance children retain useful evidence without becoming successful."""

from types import SimpleNamespace

import pytest

from tools import selfcheck


@pytest.mark.parametrize('stream', ['stdout', 'stderr'])
def test_failed_child_retains_bounded_diagnostic(monkeypatch, stream):
    output = dict(stdout='', stderr='', returncode=1)
    output[stream] = 'x' * 8000 + '\nAssertionError: 012-refactor native effects differ\n'
    monkeypatch.setattr(selfcheck, 'run_device', lambda argv: SimpleNamespace(**output))
    status, detail = selfcheck.run_check('corpus', ['-c', 'raise AssertionError()'])
    assert status == 'fail'
    assert '012-refactor native effects differ' in detail
    assert len(detail) <= 2100


def test_nonzero_child_cannot_claim_success(monkeypatch):
    monkeypatch.setattr(selfcheck, 'run_device', lambda argv: SimpleNamespace(
        stdout='{"status":"ok","detail":"52 cases"}\n',
        stderr='AssertionError: failed during cleanup\n', returncode=1))
    status, detail = selfcheck.run_check('corpus', ['-c', 'pass'])
    assert status == 'fail'
    assert 'failed during cleanup' in detail


@pytest.mark.parametrize('status', ['fail', 'needs_live', 'not_implemented'])
def test_declared_incomplete_verdict_stays_incomplete(monkeypatch, status):
    monkeypatch.setattr(selfcheck, 'run_device', lambda argv: SimpleNamespace(
        stdout='{"status":"%s","detail":"blocked"}\n' % status,
        stderr='', returncode=2))
    assert selfcheck.run_check('corpus', ['-c', 'pass']) == (status, 'blocked')
