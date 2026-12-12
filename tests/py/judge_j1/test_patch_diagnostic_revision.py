"""Prove the exact accepted metadata delta and refusal of unrelated changes."""
from copy import deepcopy
import json

import pytest

from .observations import CORPUS, cases, observe
from tools.patch_diagnostic_reference import CASE, DETAILS, HINT, corpus_expected, current_expected


def inputs():
    case = next(row for row in cases() if row['id'] == CASE)
    historical = json.loads((CORPUS / 'native' / (CASE + '.json')).read_bytes())
    return case, historical


def test_current_result_has_only_the_reviewed_metadata_and_no_effects(tmp_path):
    case, historical = inputs()
    saved = deepcopy(historical)
    expected = current_expected(case, historical)
    current = observe(case, tmp_path / 'current')
    assert current == expected and historical == saved
    finding = current['answer']['result']['blocking'][0]
    assert finding.pop('hint') == HINT and finding.pop('details') == DETAILS
    assert current == historical
    assert current['before'] == current['after']


@pytest.mark.parametrize('damage', ['input', 'message', 'score', 'action', 'effect', 'extra', 'bool-count'])
def test_revision_refuses_unreviewed_case_or_envelope(damage):
    case, historical = inputs()
    if damage == 'input': case['args']['full_text'] += 'changed'
    elif damage == 'message': historical['answer']['result']['blocking'][0]['message'] += 'changed'
    elif damage == 'score': historical['answer']['result']['score'] += 1
    elif damage == 'action': historical['answer']['result']['action']['command']['type'] = 'other'
    elif damage == 'effect': historical['after']['files'].pop('project.godot')
    elif damage == 'bool-count': historical['answer']['result']['blocking'][0]['details'] = {'match_count': False}
    else: historical['extra'] = True
    with pytest.raises(ValueError, match='exact reviewed'):
        current_expected(case, historical)


def test_other_case_is_not_normalized():
    historical = {'unreviewed': ['unchanged']}
    assert current_expected({'id': 'patch-good'}, historical) is historical


@pytest.mark.parametrize('damage', ['input', 'expect', 'extra'])
def test_snapshot_diff_rejects_an_unreviewed_corpus_record(damage):
    record = next(row for row in json.loads((CORPUS / 'catalog.json').read_bytes()) if row['id'] == CASE)
    if damage == 'input': record['args']['full_text'] += 'changed'
    elif damage == 'expect': record['expect']['result']['score'] += 1
    else: record['extra'] = True
    with pytest.raises(ValueError, match='exact reviewed'):
        corpus_expected(record)


def test_snapshot_diff_uses_the_same_exact_metadata_extension():
    record = next(row for row in json.loads((CORPUS / 'catalog.json').read_bytes()) if row['id'] == CASE)
    case, historical = inputs()
    assert corpus_expected(record) == current_expected(case, historical)['answer']
    other = {'id': 'other', 'expect': {'unmodified': True}}
    assert corpus_expected(other) is other['expect']
