"""The panel refactor is an exact outer source layer; earlier pins remain intact."""
import copy
import hashlib
from pathlib import Path

import pytest

from tests.py.panel_tf import source_inputs as inputs


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize('path', tuple(inputs.PANEL_REFACTOR))
def test_panel_refactor_reaches_its_exact_historical_preimage(path):
    raw = (ROOT / path).read_bytes()
    previous = inputs._before_revision(inputs.PANEL_REFACTOR, path, raw)
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == inputs.PANEL_REFACTOR[path]['before']
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == inputs.PANEL_REFACTOR[path]['after']


@pytest.mark.parametrize('path', tuple(inputs.PANEL_REFACTOR))
@pytest.mark.parametrize('mutation', ('extra', 'same_size', 'newline', 'reverse', 'preimage', 'old'))
def test_panel_refactor_refuses_unknown_bytes_and_damaged_reverse_steps(path, mutation):
    raw = (ROOT / path).read_bytes()
    spec = copy.deepcopy(inputs.PANEL_REFACTOR[path])
    if mutation == 'extra':
        raw += b'# unrelated change\n'
    elif mutation == 'same_size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'reverse':
        spec['reverse'][0][2] += '# unrelated historical bytes\n'
    elif mutation == 'preimage':
        spec['before'][1] = '0' * 64
    else:
        raw = inputs._before_revision(inputs.PANEL_REFACTOR, path, raw)
    revision = {path: spec}
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        inputs._before_revision(revision, path, raw)


@pytest.mark.parametrize('path', tuple(inputs.PANEL_HISTORY))
def test_panel_history_connects_the_two_exact_source_endpoints(path):
    current = (ROOT / path).read_bytes()
    intermediate = inputs._before_revision(inputs.PANEL_REFACTOR, path, current)
    previous = inputs._before_revision(inputs.PANEL_HISTORY, path, intermediate)
    assert [len(intermediate), hashlib.sha256(intermediate).hexdigest()] == inputs.PANEL_REFACTOR[path]['before']
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == inputs.PANEL_HISTORY[path]['before']
    assert inputs.before_panel_refactor(path, current) == previous


@pytest.mark.parametrize('path', tuple(inputs.PANEL_HISTORY))
@pytest.mark.parametrize('mutation', ('extra', 'same_size', 'newline', 'reverse', 'preimage', 'old'))
def test_panel_history_refuses_unknown_bytes_and_damaged_reverse_steps(path, mutation):
    current = (ROOT / path).read_bytes()
    intermediate = inputs._before_revision(inputs.PANEL_REFACTOR, path, current)
    spec = copy.deepcopy(inputs.PANEL_HISTORY[path])
    if mutation == 'extra':
        intermediate += b'# unrelated change\n'
    elif mutation == 'same_size':
        intermediate = bytes([intermediate[0] ^ 1]) + intermediate[1:]
    elif mutation == 'newline':
        intermediate = intermediate.replace(b'\n', b'\r\n', 1)
    elif mutation == 'reverse':
        spec['reverse'][0][2] += '# unrelated historical bytes\n'
    elif mutation == 'preimage':
        spec['before'][1] = '0' * 64
    else:
        intermediate = inputs._before_revision(inputs.PANEL_HISTORY, path, intermediate)
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        inputs._before_revision({path: spec}, path, intermediate)


def test_panel_refactor_does_not_claim_unrelated_source_bytes():
    raw = b'extends Node\n'
    assert inputs._before_revision(inputs.PANEL_REFACTOR, 'other.gd', raw) is raw


def test_instructions_fact_keeps_its_original_pin_through_the_panel_refactor():
    path = 'editor/native/agent_instructions.gd'
    raw = (ROOT / path).read_bytes()
    previous = inputs._before_revision(inputs.PANEL_REFACTOR, path, raw)
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == inputs.PANEL_REFACTOR[path]['before']
    assert inputs.PANEL_REFACTOR[path]['before'] == [
        9783, '222cc1b53e03159cab7ca1bb73e89c5c31d65ca1f490152d84e489de323e838d']
