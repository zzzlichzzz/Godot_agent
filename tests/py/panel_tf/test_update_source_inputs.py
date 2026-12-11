"""Updater fixes add an exact outer proof, never rebind historical captures."""
import copy
import json
from pathlib import Path

import pytest

from tests.py.frozen_capture_sources import read_source
from . import source_inputs as inputs


ROOT = Path(__file__).resolve().parents[3]
BASE = '37cd694b4e47bc2cdd2399752998f0a4cd62142a'
PATHS = tuple('editor/native/' + name + '.gd' for name in (
    'agent_locale', 'agent_panel_part4', 'agent_updater', 'agent_update_launch'))


@pytest.mark.parametrize('path', PATHS)
def test_updater_sources_preserve_the_entire_previous_proof_chain(path):
    original = read_source(BASE, path)
    current = (ROOT/path).read_bytes()
    assert inputs.before_updater(path, current) == original
    expected = original
    for revision in reversed(inputs.SOURCE_REVISIONS):
        if revision is not inputs.UPDATER and revision is not inputs.MISSING_UPDATER:
            expected = inputs._before_revision(revision, path, expected)
    assert inputs.before_d128(path, current) == expected


@pytest.mark.parametrize('path', PATHS)
@pytest.mark.parametrize('mutation', ('extra', 'same-size', 'newline', 'hunk', 'preimage'))
def test_updater_proof_rejects_any_unreviewed_endpoint_or_reverse_hunk(path, mutation):
    raw = inputs.before_integration_0104(path, (ROOT/path).read_bytes())
    spec = copy.deepcopy(inputs.UPDATER)
    if mutation == 'extra':
        raw += b'# unrelated\n'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'hunk':
        spec[path]['reverse'][0][2] += '# unrelated\n'
    else:
        spec[path]['before'][1] = '0'*64
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        inputs._before_revision(spec, path, raw)


def test_capture_reproduces_the_exact_independent_updater_facts():
    from tools.capture_updater_inputs import capture
    revisions, manifest = capture(read_source, lambda path:
        inputs.before_integration_0104(path, (ROOT/path).read_bytes()))
    assert revisions == inputs.UPDATER
    assert set(revisions) == set(PATHS)
    assert manifest == json.loads((ROOT/
        'fixtures/corpus/scene_model/updater_script_facts/manifest.json').read_bytes())
    assert [row['path'] for row in manifest['script_facts']] == list(PATHS)


@pytest.mark.parametrize('which', ('baseline', 'reference'))
def test_capture_refuses_changed_baseline_or_independent_reference(which):
    from tools.capture_updater_inputs import capture
    def changed(commit, path):
        raw = read_source(commit, path)
        return raw+b'\n' if (commit == BASE) == (which == 'baseline') else raw
    with pytest.raises(ValueError):
        capture(changed, lambda path: inputs.before_integration_0104(path, (ROOT/path).read_bytes()))
