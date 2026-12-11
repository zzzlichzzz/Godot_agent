"""Exact merge composition preserves both independent branch proof boundaries."""
import copy
import hashlib
from pathlib import Path

import pytest

from . import source_inputs as inputs


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('path', inputs.INTEGRATION_0104)
def test_composition_recovers_the_pinned_branch_endpoint_without_git(path):
    raw = (ROOT/path).read_bytes()
    spec = inputs.INTEGRATION_0104[path]
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == spec['after']
    before = inputs.before_integration_0104(path, raw)
    assert [len(before), hashlib.sha256(before).hexdigest()] == spec['before']
    assert inputs.before_integration_0104(path, before) == before
    if path.endswith('agent_entry.gd'):
        assert b'_build_modeling()' in raw and b'_build_modeling()' in before
        assert b'GODOT_AGENT_MCP_EDITOR_STATE' in raw
        assert b'GODOT_AGENT_MCP_EDITOR_STATE' not in before
    else:
        guard = b'if not FileAccess.file_exists(source):'
        assert guard in raw and guard not in before
        assert raw.index(guard) < raw.index(b'_job =')


@pytest.mark.parametrize('path', inputs.INTEGRATION_0104)
@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'hunk', 'preimage'])
def test_composition_rejects_unreviewed_bytes_or_reverse_hunks(path, mutation, monkeypatch):
    raw = (ROOT/path).read_bytes()
    spec = copy.deepcopy(inputs.INTEGRATION_0104[path])
    if mutation == 'append':
        raw += b'X'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'hunk':
        spec['reverse'][0][2] += 'X'
    else:
        spec['before'][1] = '0' * 64
    monkeypatch.setitem(inputs.INTEGRATION_0104, path, spec)
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        inputs.before_integration_0104(path, raw)
