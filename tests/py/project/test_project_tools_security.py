"""Native containment/access observations; capture OS inputs are explicit."""
from contextlib import nullcontext
import json
import os

import pytest

from tests.py.project.capability_capture import CAPTURE_ID, captured_symlink_privilege
from tests.py.project.observations import cases, load, observe
from tests.py.project.security_path_capture import PATH_SUFFIXES, transport_security_metadata
from tests.py.project.security_input_capture import CAPTURE_IDS, captured_security_inputs

ROWS = cases('security')


@pytest.mark.parametrize('row', ROWS, ids=[row['id'] for row in ROWS])
def test_project_security_corpus(row, tmp_path):
    case = load(row)
    sandbox = tmp_path / 'sandbox'
    capture = (captured_symlink_privilege(row, case, sandbox)
               if row['id'] == CAPTURE_ID else nullcontext())
    with capture, (captured_security_inputs(row, case, sandbox)
                   if row['id'] in CAPTURE_IDS else nullcontext()):
        actual = observe(case['input'], sandbox)
    if row['id'] in PATH_SUFFIXES:
        native = actual
        actual = transport_security_metadata(row, case, native,
            source_separator=os.sep, target_separator='\\')
        restored = transport_security_metadata(row, case, actual,
            source_separator='\\', target_separator=os.sep)
        assert json.dumps(restored, sort_keys=True) == json.dumps(native, sort_keys=True)
    assert actual == case['expected']
    assert actual['before'] == actual['after'], 'path observation wrote fixture bytes'
    if case['input']['kind'] == 'path':
        result = actual['result']
        if not result['classification']['in_project'] or result['classification']['is_history']:
            assert (result['read'], result['write'], result['reference']) == (False, False, False)
        if result['classification']['is_project_settings']:
            assert result['write'] is False
    else:
        # This capture lacks privilege; it is not a successful host symlink proof.
        assert actual['result']['winerror'] == 1314
