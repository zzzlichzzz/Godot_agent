"""Only observations supplied separately by the caller can satisfy a scenario."""
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.kernel.schema import validate
from .. import app, tools


BASE = dict(score=88, acceptable=True, vote_eligible=True, blocking=[], warnings=[], evidence=[],
            action={'action': 'test'}, structural_score=[1] * 7)
CLAIM = 'Проверено. {"observed":[true,false,true]}\n===DONE==='
TASK = dict(goal='Проверить прыжок', expected=[True, False, True])


def judge(scenario, initial=BASE):
    def read(text, **flags):
        assert text == CLAIM and flags == dict(allow_addons=False, allow_self_edit=False)
        return initial
    ctx = SimpleNamespace(path_policy=PathPolicy(), port=lambda name: SimpleNamespace(judge=read))
    args = dict(full_text=CLAIM, scenario=scenario)
    assert not validate(args, tools.JUDGE.args)
    result = app.call('judge', args, ctx)
    assert not validate(result, tools.JUDGE.result)
    return result


@pytest.mark.parametrize('observed, status, steps', [
    ([], 'unverified', []), ([True, False], 'unverified', []),
    ([False], 'mismatch', [1]), ([True, True, False], 'mismatch', [2, 3]),
    ([True, False, True, False], 'mismatch', [4]), ([True, False, True], 'matched', [])])
def test_compare_order_and_length_without_inference(observed, status, steps):
    result = judge(dict(TASK, observed=observed))
    behavior = result['behavior']
    assert behavior['status'] == status and behavior['goal'] == TASK['goal']
    assert behavior['expected'] == TASK['expected'] and behavior['observed'] == observed
    assert [d['step'] for d in behavior['differences']] == steps
    assert behavior['source'] == ('caller' if observed else 'none')
    assert result['acceptable'] == result['vote_eligible'] == (status == 'matched')
    assert result['score'] == (BASE['score'] if status == 'matched' else 0)
    assert bool(behavior['next_step']) == (status != 'matched')
    assert 'behavior' not in BASE and not BASE['blocking'] and not BASE['evidence']


def test_claim_does_not_supply_evidence_and_comparison_cannot_clear_blocks():
    assert judge(TASK)['behavior']['status'] == 'unverified'
    issue = dict(severity='blocking', category='schema', message='invalid action')
    initial = dict(BASE, acceptable=False, vote_eligible=False, score=0, blocking=[issue], evidence=['prior'] * 12)
    for events in (TASK['expected'], [False]):
        result = judge(dict(TASK, observed=events), initial)
        assert not result['acceptable'] and not result['vote_eligible'] and result['score'] == 0
        assert result['blocking'][0] == issue and result['evidence'] == initial['evidence']
        assert result['action'] == BASE['action'] and result['structural_score'] == BASE['structural_score']


@pytest.mark.parametrize('bad', [None, {}, False, dict(TASK, goal=' '), dict(TASK, goal='\x00'),
    dict(TASK, expected=[]), dict(TASK, expected=[1]), dict(TASK, expected=[True]*33),
    dict(TASK, steps=['первый']), dict(TASK, steps=['x', 'y', '\n']), dict(TASK, observed='true'),
    dict(TASK, observed=[1]), dict(TASK, observed=[True]*33), dict(TASK, observed=[None]),
    dict(TASK, approve=True), dict(TASK, command='run'), dict(TASK, goal='x'*501)])
def test_bad_input_refused_before_project_access(bad):
    ctx = SimpleNamespace(path_policy=PathPolicy(), port=lambda name: pytest.fail('unexpected IO'))
    with pytest.raises(AppError) as exc:
        app.call('judge', dict(full_text=CLAIM, scenario=bad), ctx)
    assert exc.value.kind == 'invalid_input'
