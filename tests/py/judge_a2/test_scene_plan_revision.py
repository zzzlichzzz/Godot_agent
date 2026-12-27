from copy import deepcopy

import pytest

from . import scene_plan_revision as revision
from .observations import cases


TARGET_CASES = [case for case in cases() if case['id'] in revision.CASE_IDS]


@pytest.mark.parametrize('case', TARGET_CASES, ids=lambda case: case['id'])
def test_scene_plan_revision_round_trips_exact_observations(case):
    historical = revision._historical_observation(case['id'])
    current = revision.transport_scene_plan(
        case, historical, source='historical', target='current')
    assert revision.transport_scene_plan(
        case, current, source='current', target='historical') == historical


@pytest.mark.parametrize('case', TARGET_CASES, ids=lambda case: case['id'])
def test_scene_plan_revision_rejects_changed_observation(case):
    historical = revision._historical_observation(case['id'])
    current = revision.transport_scene_plan(
        case, historical, source='historical', target='current')
    damaged = deepcopy(current)
    damaged['result']['message'] = 'edited result'
    with pytest.raises(ValueError, match='Unreviewed scene-plan A2 observation'):
        revision.transport_scene_plan(case, damaged, source='current', target='historical')


def test_scene_plan_revision_rejects_changed_case_bytes():
    case = deepcopy(TARGET_CASES[0])
    case['group'] += '_changed'
    historical = revision._historical_observation(case['id'])
    with pytest.raises(ValueError, match='Unreviewed scene-plan A2 case bytes'):
        revision.transport_scene_plan(case, historical, source='historical', target='current')


def test_scene_plan_revision_rejects_changed_source_pin(monkeypatch):
    source = dict(revision.SOURCE)
    source['sha256'] = '0' * 64
    monkeypatch.setattr(revision, 'SOURCE', source)
    case = TARGET_CASES[0]
    historical = revision._historical_observation(case['id'])
    with pytest.raises(ValueError, match='does not match its source revision'):
        revision.transport_scene_plan(case, historical, source='historical', target='current')


def test_scene_plan_revision_rejects_unknown_direction():
    case = TARGET_CASES[0]
    historical = revision._historical_observation(case['id'])
    with pytest.raises(ValueError, match='Unknown scene-plan A2 revision direction'):
        revision.transport_scene_plan(case, historical, source='current', target='current')
