"""Reversible casing metadata never changes transaction state or disk snapshots."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from tests.py.project import test_project_tools_casing as reference
from tests.py.project import casing_path_capture as capture
from tests.py.project.observations import cases, load, observe

IDS = ('casing-002-commit', 'casing-005-rollback_failure')
ROWS = [row for row in cases('casing') if row['id'] in IDS]


def posix_metadata(actual):
    result = deepcopy(actual)
    value = result['result']
    for field in ('renames', 'failed_renames'):
        value[field] = [[path.replace('\\', '/') for path in pair] for pair in value[field]]
    if value['failure'] is not None:
        value['failure']['message'] = value['failure']['message'].replace('\\\\', '/')
    return result


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_complete_original_casing_assertion_on_posix_metadata(row, tmp_path, monkeypatch):
    actual = posix_metadata(observe(load(row)['input'], tmp_path/'real'))
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'), raising=False)
    monkeypatch.setattr(reference, 'observe', lambda *args: deepcopy(actual))
    reference.test_project_casing_corpus(row, tmp_path)


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
@pytest.mark.parametrize('source,target', [('/', '/'), ('/', '\\'), ('\\', '/'), ('\\', '\\')])
def test_casing_metadata_roundtrip(row, source, target, tmp_path):
    record = load(row)
    native = observe(record['input'], tmp_path/'real')
    carried = capture.transport_casing_metadata(row, record, posix_metadata(native),
        source_separator='/', target_separator=source)
    original = deepcopy(carried)
    result = capture.transport_casing_metadata(row, record, carried,
        source_separator=source, target_separator=target)
    assert capture.transport_casing_metadata(row, record, result,
        source_separator=target, target_separator=source) == original
    assert carried == original
    for field in ('before', 'after'):
        assert result[field] == native[field]
    for field in ('middle', 'state', 'rollback_succeeded'):
        assert result['result'][field] == native['result'][field]


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
@pytest.mark.parametrize('damage', ['input', 'expected', 'row', 'root', 'mixed', 'order', 'missing', 'extra', 'failure'])
def test_casing_transport_rejects_undeclared_record_or_carrier(row, damage, tmp_path):
    record = load(row)
    actual = posix_metadata(observe(record['input'], tmp_path/'real'))
    row = deepcopy(row)
    if damage == 'input':
        record['input']['mode'] = True
    elif damage == 'expected':
        record['expected']['result']['state'] = 'untrusted'
    elif damage == 'row':
        row['bytes'] += 1
    elif damage == 'root':
        actual['result']['renames'][0][0] = '<foreign>/project/CaseDir'
    elif damage == 'mixed':
        actual['result']['renames'][0][0] = '<sandbox>\\project/CaseDir'
    elif damage == 'order':
        actual['result']['renames'].reverse()
    elif damage == 'missing':
        actual['result'].pop('failed_renames')
    elif damage == 'extra':
        actual['result']['renames'].append(['foreign', 'destination'])
    else:
        actual['result']['failure'] = dict(error='OtherError', message='untrusted')
    with pytest.raises(ValueError):
        capture.transport_casing_metadata(row, record, actual, source_separator='/', target_separator='\\')


@pytest.mark.parametrize('damage', ['state', 'rollback', 'middle', 'before', 'after'])
def test_original_casing_assertion_retains_transaction_and_byte_corruption(damage, tmp_path, monkeypatch):
    row = ROWS[1]
    actual = posix_metadata(observe(load(row)['input'], tmp_path/'real'))
    if damage == 'state':
        actual['result']['state'] = 'committed'
    elif damage == 'rollback':
        actual['result']['rollback_succeeded'] = True
    else:
        target = actual['result']['middle'] if damage == 'middle' else actual[damage]
        key = next(iter(target['files']))
        target['files'][key] = '0'*64
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    monkeypatch.setattr(reference, 'observe', lambda *_: deepcopy(actual))
    with pytest.raises(AssertionError):
        reference.test_project_casing_corpus(row, tmp_path)


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_unadapted_native_casing_keeps_physical_state_and_bytes(row, tmp_path):
    import os
    sandbox = tmp_path/'real'
    actual = observe(load(row)['input'], sandbox)
    assert actual['result']['renames'] == capture._pairs(os.sep)
    physical = sandbox/'project/casedir/INNERDIR/item.txt'
    assert physical.read_bytes()
    assert [item.name for item in physical.parent.iterdir()] == ['item.txt']
    assert 'INNERDIR' in [item.name for item in physical.parent.parent.iterdir()]
    if row['id'] == IDS[1]:
        assert actual['result']['failure'] == capture._failure(os.sep)
        assert actual['after'] == actual['result']['middle']
        assert actual['result']['rollback_succeeded'] is False
    else:
        assert actual['result']['state'] == 'committed'
        assert actual['result']['failure'] is None
