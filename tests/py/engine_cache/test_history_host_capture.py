"""Native errors/identities remain independently observable, not oracle answers."""
from copy import deepcopy
import os
from types import SimpleNamespace

import pytest

from tests.py.engine_cache import observations, history_operations
from tests.py.engine_cache import history_host_capture as capture
from tests.py.engine_cache import test_history_reference as reference
from tests.py.engine_cache.test_history_stream_capture import row_for


@pytest.mark.parametrize('identity', capture.ERROR_IDS)
@pytest.mark.parametrize('source,target', [('posix', 'windows'), ('windows', 'posix'),
                                          ('posix', 'posix'), ('windows', 'windows')])
def test_exact_error_dialect_roundtrip(identity, source, target):
    row = row_for(identity)
    actual = deepcopy(row['expected'])
    error = capture._error(identity, source)
    if identity == capture.ERROR_IDS[0]:
        actual['result']['result'] = error
    else:
        actual['result'] = error
    baseline = deepcopy(actual)
    moved = capture.transport_history_error(row, actual, source_dialect=source, target_dialect=target)
    assert capture.transport_history_error(row, moved, source_dialect=target, target_dialect=source) == baseline
    assert actual == baseline


@pytest.mark.parametrize('identity', capture.ERROR_IDS)
def test_posix_errors_pass_original_complete_assertion(identity, tmp_path, monkeypatch):
    original = reference.observe

    def posix_error(*args):
        actual = original(*args)
        error = capture._error(identity, 'posix')
        if identity == capture.ERROR_IDS[0]:
            actual['result']['result'] = error
        else:
            actual['result'] = error
        return actual

    monkeypatch.setattr(reference, 'observe', posix_error)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(name='posix', sep='/'))
    reference.test_history_corpus(row_for(identity), tmp_path)


@pytest.mark.parametrize('identity', capture.ERROR_IDS)
@pytest.mark.parametrize('damage', ['class', 'errno', 'path', 'extra', 'record', 'expected'])
def test_error_capture_rejects_changed_carriers_and_provenance(identity, damage):
    row = deepcopy(row_for(identity))
    actual = deepcopy(row['expected'])
    error = actual['result']['result'] if identity == capture.ERROR_IDS[0] else actual['result']
    if damage == 'class':
        error['error'] = 'OSError'
    elif damage == 'errno':
        error['errno'] = True
    elif damage == 'path':
        error['message'] += '/foreign'
    elif damage == 'extra':
        error['extra'] = None
    elif damage == 'record':
        row['input']['extra'] = True
    else:
        row['expected']['before'] = {}
    with pytest.raises(ValueError):
        capture.transport_history_error(row, actual, source_dialect='windows', target_dialect='posix')


@pytest.mark.parametrize('identity', capture.ERROR_IDS)
def test_error_transport_preserves_corrupt_payload_failure(identity):
    row = row_for(identity)
    actual = deepcopy(row['expected'])
    actual['after']['files']['project/A.txt']['sha256'] = '0'*64
    moved = capture.transport_history_error(row, actual, source_dialect='windows', target_dialect='windows')
    assert moved != row['expected']


@pytest.mark.parametrize('identity', capture.DUPLICATE_INPUTS)
def test_physical_input_keeps_original_duplicate_decision_and_removes_alias(identity, tmp_path):
    row, sandbox = row_for(identity), tmp_path/'owned'
    original = history_operations.run_history
    with capture.captured_duplicate_input(row, sandbox) as trace:
        actual = observations.observe(row['input'], sandbox)
    assert history_operations.run_history is original
    assert actual == row['expected']
    assert trace == [{'alias': capture.ALIASES[identity], 'status': 'existing' if os.name == 'nt' else 'created'}]
    assert sorted(path.name for path in (sandbox/'project').iterdir()) == ['.agent_history', 'A.txt', 'B.txt', 'project.godot']


@pytest.mark.parametrize('identity', capture.DUPLICATE_INPUTS)
def test_unadapted_host_duplicate_identity_and_distinct_case_are_not_replaced(identity, tmp_path):
    row, sandbox = row_for(identity), tmp_path/'native'
    actual = observations.observe(row['input'], sandbox)
    alias, target = sandbox/'project'/capture.ALIASES[identity], sandbox/'project/A.txt'
    if alias.exists() and alias.samefile(target):
        assert actual['result']['error'] == 'ValueError'
        assert actual['result']['message'] == 'Batch change contains duplicate physical paths'
    else:
        assert actual['result']['error'] == 'FileNotFoundError'
        assert not alias.exists()
    assert not (sandbox/'project/.agent_history/journal.json').exists()
    assert not list((sandbox/'project/.agent_history/snapshots').iterdir())


def test_unadapted_directory_error_is_real_and_preserves_files(tmp_path):
    row, sandbox = row_for(capture.ERROR_IDS[0]), tmp_path/'native'
    actual = observations.observe(row['input'], sandbox)
    error = actual['result']['result']
    assert (error['error'], error['errno']) == (('PermissionError', 13) if os.name == 'nt' else ('IsADirectoryError', 21))
    assert actual['result']['preserved'] is True
    assert actual['after']['files'] == actual['before']['files']
    assert (sandbox/'project/.agent_history/journal.json').is_dir()
