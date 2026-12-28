from copy import deepcopy
import os
from types import SimpleNamespace

import pytest

from . import scene_plan_revision as revision
from . import test_reference as reference
from .observations import cases, observe


TARGET_CASES = [case for case in cases() if case['id'] in revision.CASE_IDS]
LONG_PLAN = next(case for case in TARGET_CASES if case['id'] == 'scene_actions-reject-too-many')


@pytest.mark.parametrize('separator', ['/', '\\'])
def test_long_scene_plan_parity_in_both_path_dialects(tmp_path, monkeypatch, separator):
    actual = observe(LONG_PLAN, tmp_path / 'native')
    for field in ('normalized', 'normalized_again'):
        assert actual['result'][field][1] == os.sep.join(('<sandbox>', 'project', 'scene.tscn'))
        actual['result'][field][1] = separator.join(('<sandbox>', 'project', 'scene.tscn'))
    original = deepcopy(actual)
    monkeypatch.setattr(reference, 'observe', lambda case, sandbox: actual)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep=separator))
    reference.test_native_parity(LONG_PLAN, tmp_path)
    assert actual == original


@pytest.mark.parametrize('field', ['normalized', 'normalized_again'])
@pytest.mark.parametrize('path', ['<sandbox>\\project\\scene.tscn', '<sandbox>/project/other.tscn'])
def test_posix_scene_plan_rejects_mixed_or_changed_paths(field, path):
    historical = revision._historical_observation(LONG_PLAN['id'])
    actual = revision.transport_scene_plan(LONG_PLAN, historical, source='historical',
                                           target='current', current_separator='/')
    actual['result'][field][1] = path
    with pytest.raises(ValueError, match='Unreviewed scene-plan A2 observation'):
        revision.transport_scene_plan(LONG_PLAN, actual, source='current', target='historical',
                                      current_separator='/')


def test_scene_plan_rejects_unknown_separator_and_changed_fixture(monkeypatch):
    historical = revision._historical_observation(LONG_PLAN['id'])
    with pytest.raises(ValueError, match='path separator'):
        revision.transport_scene_plan(LONG_PLAN, historical, source='historical', target='current',
                                      current_separator='//')
    damaged = deepcopy(revision.CASES)
    damaged[LONG_PLAN['id']]['result']['normalized'][1] = '<sandbox>\\project\\other.tscn'
    monkeypatch.setattr(revision, 'CASES', damaged)
    with pytest.raises(ValueError, match='path fixture'):
        revision.transport_scene_plan(LONG_PLAN, historical, source='historical', target='current',
                                      current_separator='/')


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
