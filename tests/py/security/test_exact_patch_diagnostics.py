"""Counted diagnostics do not relax exact matching or publish the search text."""
import json

import pytest

from python.modules.assistant.write.operations.proposal import judge_hint, validation_reason
from python.runtime.bootstrap import build_agent
from tests.py.transfer_t1.test_write import ok, physical


@pytest.fixture
def client(tmp_path, monkeypatch):
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'config'))
    return build_agent(profile='test', project_root=project, state_dir=tmp_path / 'state'), project, tmp_path / 'state'


@pytest.mark.parametrize('count', [0, 2])
@pytest.mark.parametrize('transaction', [False, True])
def test_patch_mismatch_reports_count_without_effects(client, count, transaction):
    agent, project, _ = client
    (project / 'notes.txt').write_bytes(b'PRIVATE_CANARY\n' * count)
    operation = dict(action='patch_file', path='res://notes.txt', search='PRIVATE_CANARY', replace='changed')
    action = dict(action='transaction', operations=[operation]) if transaction else operation
    before = physical(project)
    error = agent.call('assistant_plan', {'action': action})
    assert not error['ok'] and error['kind'] == 'invalid_input'
    assert error['details'] == {'match_count': count, 'path': 'res://notes.txt'}
    assert ('не найден' if count == 0 else 'несколько') in error['hint'].lower()
    assert 'PRIVATE_CANARY' not in str(error) and str(project) not in str(error)
    assert physical(project) == before


def test_overlapping_positions_rejected_before_journal_without_revealing_search(client):
    agent, project, state = client
    (project / 'notes.txt').write_bytes(b'PRIVATE_PRIVATE_PRIVATE\r\n')
    before = physical(project)
    error = agent.call('assistant_plan', {'action': dict(action='patch_file', path='res://notes.txt',
                       search='PRIVATE_PRIVATE', replace='changed')})
    assert not error['ok'] and error['kind'] == 'invalid_input'
    assert error['details'] == {'match_count': 2, 'path': 'res://notes.txt'}
    assert 'PRIVATE' not in str(error) and not list(state.rglob('plan_*.jsonl'))
    assert physical(project) == before


def test_unique_exact_patch_still_requires_confirm_and_rolls_back(client):
    agent, project, _ = client
    (project / 'notes.txt').write_bytes(b'line one\r\nexact target\r\n')
    before = physical(project)
    plan = ok(agent, 'assistant_plan', {'action': dict(action='patch_file', path='res://notes.txt',
              search='exact target\n', replace='changed\n')})
    assert physical(project) == before
    receipt = ok(agent, 'assistant_confirm', dict(plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert (project / 'notes.txt').read_bytes() == b'line one\nchanged\n'
    ok(agent, 'assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert physical(project) == before


@pytest.mark.parametrize('count', [0, 2])
def test_counted_judge_error_has_specific_safe_model_hint(count):
    hint = validation_reason(f'patch search occurs {count} times, expected exactly 1')
    assert hint and ('не найден' if count == 0 else 'несколько') in hint.lower()
    assert 'ровно один раз' in hint


@pytest.mark.parametrize('count', [0, 2, 2147483647])
@pytest.mark.parametrize('transaction', [False, True])
def test_counted_correction_keeps_exact_match_rule_and_no_untrusted_text(count, transaction):
    message = ('patch_file должен иметь одно точное совпадение: res://PRIVATE_CANARY.txt' if transaction
               else f'patch search occurs {count} times, expected exactly 1')
    details = {'match_count': count, 'path': 'res://PRIVATE_CANARY.txt'} if transaction else None
    hint = validation_reason(message, details)
    assert str(count) in hint and 'ровно один раз' in hint and 'PRIVATE_CANARY' not in hint


@pytest.mark.parametrize('count', [0, 2])
@pytest.mark.parametrize('compiled', [False, True])
def test_transaction_judge_uses_counted_owner_error_without_effects(client, count, compiled):
    agent, project, _ = client
    (project / 'notes.txt').write_bytes(b'PRIVATE_CANARY\n' * count)
    operation = dict(action='patch_file', path='res://notes.txt', search='PRIVATE_CANARY', replace='changed')
    action = (dict(action='project_command', command=dict(type='atomic_files', operations=[operation])) if compiled
              else dict(action='transaction', operations=[operation]))
    before = physical(project)
    checked = ok(agent, 'judge', {'full_text': '```agent_action\n' + json.dumps(action) + '\n```\n===DONE==='})
    assert not checked['acceptable'] and len(checked['blocking']) == 1
    finding = checked['blocking'][0]
    assert finding['details'] == {'match_count': count, 'path': 'res://notes.txt'}
    assert finding['message'] == 'patch_file должен иметь одно точное совпадение: res://notes.txt'
    assert ('не найден' if count == 0 else 'несколько') in judge_hint(checked, action).lower()
    assert 'PRIVATE_CANARY' not in str(finding) and str(project) not in str(finding)
    assert physical(project) == before


@pytest.mark.parametrize('count', [True, -1, 1, 2147483648, 'PRIVATE_CANARY'])
def test_untrusted_or_unbounded_count_never_enters_model_hint(count):
    hint = validation_reason('patch_file должен иметь одно точное совпадение: res://notes.txt',
                             {'match_count': count, 'path': 'PRIVATE_CANARY'})
    assert 'PRIVATE_CANARY' not in hint and 'несколько' not in hint and 'не найден' not in hint
