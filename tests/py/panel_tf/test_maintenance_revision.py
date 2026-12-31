"""The historical bridge accepts exact endpoints, never unrelated source drift."""
import copy
import hashlib
from pathlib import Path

import pytest

from tests.py.panel_tf import source_inputs as inputs


ROOT = Path(__file__).resolve().parents[3]
PATHS = tuple(inputs.POST_D134_MAINTENANCE)


def maintenance_source(path):
    current = (ROOT/path).read_bytes()
    for revision in reversed(inputs.SOURCE_REVISIONS):
        if revision is inputs.POST_D134_MAINTENANCE:
            return current
        current = inputs._before_revision(revision, path, current)
        if revision is inputs.PANEL_REFACTOR:
            current = inputs._before_revision(inputs.PANEL_HISTORY, path, current)
    raise AssertionError('Historical maintenance bridge is missing')


@pytest.mark.parametrize('path', PATHS)
def test_maintenance_bridge_recovers_the_existing_preimage_pin(path):
    spec = inputs.POST_D134_MAINTENANCE[path]
    before = inputs._before_revision(inputs.POST_D134_MAINTENANCE,
        path, maintenance_source(path))
    assert [len(before), hashlib.sha256(before).hexdigest()] == spec['before']


@pytest.mark.parametrize('path', PATHS)
@pytest.mark.parametrize('mutation', ('append', 'same_length', 'newlines'))
def test_maintenance_bridge_refuses_unreviewed_endpoint_drift(path, mutation):
    current = maintenance_source(path)
    if mutation == 'append':
        current += b'# unrelated edit\n'
    elif mutation == 'same_length':
        current = bytes([current[0] ^ 1]) + current[1:]
    else:
        current = current.replace(b'\r\n', b'\n') if b'\r\n' in current else current.replace(b'\n', b'\r\n')
    with pytest.raises(ValueError, match='Unexpected source input'):
        inputs._before_revision(inputs.POST_D134_MAINTENANCE, path, current)


@pytest.mark.parametrize('path', PATHS)
def test_maintenance_bridge_refuses_a_corrupted_reverse_hunk(path):
    revision = copy.deepcopy(inputs.POST_D134_MAINTENANCE)
    revision[path]['reverse'][0][2] += '# unrelated preimage edit\n'
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        inputs._before_revision(revision, path, maintenance_source(path))


@pytest.mark.parametrize('path', PATHS)
def test_maintenance_bridge_refuses_a_rebound_preimage_pin(path):
    revision = copy.deepcopy(inputs.POST_D134_MAINTENANCE)
    revision[path]['before'][1] = '0' * 64
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        inputs._before_revision(revision, path, maintenance_source(path))


def test_maintenance_bridge_does_not_claim_unrelated_sources():
    raw = b'extends Node\n'
    assert inputs._before_revision(inputs.POST_D134_MAINTENANCE,
        'unrelated.gd', raw) is raw


@pytest.mark.parametrize('path', tuple(inputs.SCENE_OPS))
def test_editor_history_revisions_reject_drift_at_every_step(path):
    raw = (ROOT / path).read_bytes()
    for transition in (inputs.SCENE_OPS, inputs.EDITOR_CONTEXT):
        if path not in transition:
            continue
        with pytest.raises(ValueError, match='Unexpected source input'):
            inputs._before_revision(transition, path, raw[:-1] + b'!')
        damaged = copy.deepcopy(transition)
        damaged[path]['reverse'][0][2] += 'X'
        with pytest.raises(ValueError, match='Unexpected source preimage'):
            inputs._before_revision(damaged, path, raw)
        raw = inputs._before_revision(transition, path, raw)
    if path in inputs.EDITOR_CONTEXT:
        assert inputs.SCENE_OPS[path]['before'] == inputs.EDITOR_CONTEXT[path]['after']
