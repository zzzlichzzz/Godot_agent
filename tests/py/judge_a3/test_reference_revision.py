"""Constrain the D131 metadata extension without generating replacement goldens."""
from copy import deepcopy
import json
import shutil

import pytest

from .observations import CORPUS, cases
from . import reference_revision as revision


CASES = cases()


def historical(case):
    return json.loads((CORPUS / 'observations' / (case['id'] + '.json')).read_text(encoding='utf-8'))


@pytest.mark.parametrize('case', CASES, ids=lambda case: case['id'])
def test_revision_preserves_every_other_historical_field(case):
    original_case = deepcopy(case)
    old = historical(case)
    untouched = deepcopy(old)
    revised = revision.current_expected(case, old)
    restored = deepcopy(revised)
    result = restored['result'] if isinstance(restored['result'], dict) else {}
    for key in ('prepare_rename', 'prepare_rename_again'):
        prepared = result.get(key)
        if not isinstance(prepared, dict) or 'files' not in prepared:
            continue
        details = prepared.pop('unverified_details')
        assert all(type(included) is bool for note, included in details)
        if case['id'] in revision.INCLUDED_CASES:
            assert prepared['unverified_references'] == [revision.INCLUDED_NOTE]
            prepared['unverified_references'] = [revision.OLD_INCLUDED_NOTE]
    if case['id'] in revision.INCLUDED_CASES:
        result['public']['unverified_references'] = [revision.OLD_INCLUDED_NOTE]
    assert revision.canonical(restored) == revision.canonical(old)
    assert case == original_case and old == untouched
    assert revision.current_expected(case, old) == revised


@pytest.mark.parametrize('ident,included', [
    ('unknown-probable-False', False), ('unknown-strict-True', True), ('unknown-probable-True', True)])
def test_details_are_grounded_in_original_action_and_unknown_receiver(ident, included):
    case = next(case for case in CASES if case['id'] == ident)
    assert case['input']['allow_unverified'] is included
    assert case['files']['src/unknown.gd'] == 'extends Node\nfunc invoke(target):\n\ttarget.receive(3)\n'
    expected = revision.current_expected(case, historical(case))
    note = revision.INCLUDED_NOTE if included else revision.EXCLUDED_NOTE
    for key in ('prepare_rename', 'prepare_rename_again'):
        assert expected['result'][key]['unverified_details'] == [[note, included]]
        assert expected['result'][key]['unverified_references'] == [note]


def test_only_33_successful_preparations_receive_private_details():
    changed = []
    nonempty = 0
    for case in CASES:
        old = historical(case)
        revised = revision.current_expected(case, old)
        if revised != old:
            changed.append(case['id'])
        result = revised['result'] if isinstance(revised['result'], dict) else {}
        for key in ('prepare_rename', 'prepare_rename_again'):
            prepared = result.get(key)
            if isinstance(prepared, dict) and 'unverified_details' in prepared:
                assert len(prepared['unverified_details']) == prepared['unverified_count']
                nonempty += bool(prepared['unverified_details'])
    assert len(changed) == 33
    assert nonempty == 6  # Three original cases, each prepared twice.


@pytest.mark.parametrize('field', ['allow_unverified', 'files', 'id', 'mode', 'boolean_type'])
def test_revision_refuses_changed_inputs(field):
    case = deepcopy(next(case for case in CASES if case['id'] == 'unknown-strict-True'))
    old = historical(case)
    if field == 'files':
        case['files']['src/unknown.gd'] += '# changed\n'
    elif field == 'id':
        case['id'] = '../unknown'
    elif field == 'boolean_type':
        case['input']['allow_unverified'] = 1
    else:
        case['input'][field] = False if field == 'allow_unverified' else 'probable'
    with pytest.raises(AssertionError):
        revision.current_expected(case, old)


@pytest.mark.parametrize('field', ['result', 'before', 'after'])
def test_revision_refuses_changed_historical_expectation(field):
    case = next(case for case in CASES if case['id'] == 'unknown-strict-True')
    old = historical(case)
    old[field] = {}
    with pytest.raises(AssertionError, match='Historical A3 expectation changed'):
        revision.current_expected(case, old)


@pytest.mark.parametrize('artifact', ['catalog.json', 'observations/unknown-strict-True.json'])
def test_revision_refuses_byte_or_newline_drift_before_extending(tmp_path, monkeypatch, artifact):
    case = next(case for case in CASES if case['id'] == 'unknown-strict-True')
    old = historical(case)
    target = tmp_path / 'reference'
    shutil.copytree(CORPUS, target)
    path = target / artifact
    path.write_bytes(path.read_bytes() + b'\r\n')
    monkeypatch.setattr(revision, 'CORPUS', target)
    with pytest.raises(AssertionError):
        revision.current_expected(case, old)
