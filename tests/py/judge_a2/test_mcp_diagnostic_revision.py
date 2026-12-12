"""Reject every delta except the approved hint for one unchanged historical case."""
from copy import deepcopy
import json

import pytest

from .mcp_diagnostic_revision import CASE, RESULTS, transport_diagnostic
from .observations import CORPUS, cases, observe


def test_current_diagnostic_is_exact_and_old_observation_is_unchanged(tmp_path):
    case = next(row for row in cases() if row['id'] == CASE['id'])
    assert case == CASE
    historical = json.loads((CORPUS/'observations'/(CASE['id']+'.json')).read_bytes())
    assert historical['result'] == RESULTS['historical']
    current = observe(case, tmp_path/'current')
    assert current['result'] == RESULTS['current']
    assert current['before'] == current['after'] == historical['before'] == historical['after']
    assert transport_diagnostic(case, current, source='current', target='historical') == historical
    assert transport_diagnostic(case, historical, source='historical', target='current') == current


@pytest.mark.parametrize('source,target', [('current', 'historical'), ('historical', 'current')])
@pytest.mark.parametrize('damage', ['id', 'group', 'action', 'error', 'message', 'extra-result'])
def test_revision_refuses_unreviewed_case_or_result(source, target, damage):
    case, result = deepcopy(CASE), deepcopy(RESULTS[source])
    if damage == 'id':
        case['id'] += '-other'
    elif damage == 'group':
        case['group'] = 'other'
    elif damage == 'action':
        case['action']['operations'][0]['op'] = 'other'
    elif damage == 'error':
        result['error'] = 'ValueError'
    elif damage == 'message':
        result['message'] += ' unrelated'
    else:
        result['extra'] = True
    with pytest.raises(ValueError, match='exact reviewed'):
        transport_diagnostic(case, {'result': result}, source=source, target=target)


@pytest.mark.parametrize('source,target', [('other', 'current'), ('current', 'other'), ('current', 'current')])
def test_revision_requires_a_known_direction(source, target):
    with pytest.raises(ValueError, match='direction'):
        transport_diagnostic(CASE, {'result': RESULTS['current']}, source=source, target=target)


def test_revision_never_masks_project_or_envelope_differences():
    original = {'result': deepcopy(RESULTS['current']), 'before': {'bytes': 'old'},
                'after': {'bytes': 'changed'}, 'extra': ['unreviewed']}
    saved = deepcopy(original)
    translated = transport_diagnostic(CASE, original, source='current', target='historical')
    assert original == saved
    assert translated == dict(saved, result=RESULTS['historical'])
    translated['extra'].append('other')
    assert original == saved
