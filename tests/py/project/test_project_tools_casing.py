"""Real Windows parent casing/rollback state on owned synthetic fixture copies."""
import pytest
import os

from tests.py.project.observations import cases, load, observe
from tests.py.project.casing_path_capture import PATH_IDS, transport_casing_metadata

ROWS = cases('casing')


@pytest.mark.parametrize('row', ROWS, ids=[row['id'] for row in ROWS])
def test_project_casing_corpus(row, tmp_path):
    case = load(row)
    actual = observe(case['input'], tmp_path / 'sandbox')
    if row['id'] in PATH_IDS:
        native = actual
        actual = transport_casing_metadata(row, case, native, source_separator=os.sep, target_separator='\\')
        assert transport_casing_metadata(row, case, actual, source_separator='\\', target_separator=os.sep) == native
    assert actual == case['expected']
    if case['input']['mode'] in ('rollback', 'bad_depth', 'apply_failure'):
        assert actual['before'] == actual['after'], 'rollback did not restore exact casing/bytes'
    if case['input']['mode'] == 'rollback_failure':
        assert actual['result']['rollback_succeeded'] is False
        assert actual['result']['failed_renames']
        assert actual['after'] == actual['result']['middle'], 'failed recovery lost retained data'
