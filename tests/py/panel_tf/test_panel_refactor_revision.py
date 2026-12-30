"""The panel refactor is an exact outer source layer; earlier pins remain intact."""
import copy
import hashlib
from pathlib import Path

import pytest

from python.formats import gdscript
from tests.py.frozen_capture_sources import REFERENCE, REFERENCE_PATH, REFERENCE_PIN, read_source
from tests.py.panel_tf import source_inputs as inputs
from tools.capture_native_semantics import extract, load_reference


ROOT = Path(__file__).resolve().parents[3]


def at_pending(path):
    return inputs._before_revision(inputs.INSTRUCTION_UPDATE, path, (ROOT / path).read_bytes())


def at_replies(path):
    return inputs._before_revision(inputs.PANEL_PENDING, path, at_pending(path))


def at_requests(path):
    return inputs._before_revision(inputs.PANEL_REPLIES, path, at_replies(path))


def at_refactor(path):
    return inputs._before_revision(inputs.PANEL_REQUESTS, path, at_requests(path))


def endpoint(layer, path):
    if layer is inputs.PANEL_REFACTOR:
        return at_refactor(path)
    if layer is inputs.PANEL_REQUESTS:
        return at_requests(path)
    if layer is inputs.PANEL_REPLIES:
        return at_replies(path)
    if layer is inputs.PANEL_PENDING:
        return at_pending(path)
    return (ROOT / path).read_bytes()


@pytest.mark.parametrize('path', sorted(inputs.PANEL_REQUESTS.keys() | inputs.PANEL_PENDING.keys() | inputs.INSTRUCTION_UPDATE.keys()))
def test_request_handlers_match_the_frozen_independent_extractor_before_and_after(path):
    native = load_reference(read_source(REFERENCE, REFERENCE_PATH),
                            dict(bytes=REFERENCE_PIN[0], sha256=REFERENCE_PIN[1]))
    before, after = at_refactor(path), (ROOT / path).read_bytes()
    methods = extract(native, path, before, ())['handlers']
    for raw in (before, at_requests(path), at_replies(path), at_pending(path), after):
        fact = extract(native, path, raw, methods)
        assert (fact['LF'], fact['CRLF']) == (raw.count(b'\n'), 0)
        source = raw.decode('utf8')
        assert gdscript.handlers(source) == fact['handlers']
        assert sorted(gdscript.custom_signals(source)) == fact['custom_signals']
        assert {m: gdscript.method_connected(source, m) for m in fact['connected']} == fact['connected']


PANEL_LAYERS = [(layer, path) for layer in (
    inputs.PANEL_REFACTOR, inputs.PANEL_REQUESTS, inputs.PANEL_REPLIES, inputs.PANEL_PENDING,
    inputs.INSTRUCTION_UPDATE) for path in layer]


@pytest.mark.parametrize('layer,path', PANEL_LAYERS)
def test_panel_refactor_reaches_its_exact_historical_preimage(layer, path):
    raw = endpoint(layer, path)
    previous = inputs._before_revision(layer, path, raw)
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == layer[path]['before']
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == layer[path]['after']


@pytest.mark.parametrize('layer,path', PANEL_LAYERS)
@pytest.mark.parametrize('mutation', ('extra', 'same_size', 'newline', 'reverse', 'preimage', 'old'))
def test_panel_refactor_refuses_unknown_bytes_and_damaged_reverse_steps(layer, path, mutation):
    raw = endpoint(layer, path)
    spec = copy.deepcopy(layer[path])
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
        raw = inputs._before_revision(layer, path, raw)
    revision = {path: spec}
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        inputs._before_revision(revision, path, raw)


@pytest.mark.parametrize('path', tuple(inputs.PANEL_HISTORY))
def test_panel_history_connects_the_two_exact_source_endpoints(path):
    current = (ROOT / path).read_bytes()
    intermediate = inputs._before_revision(inputs.PANEL_REFACTOR, path, at_refactor(path))
    previous = inputs._before_revision(inputs.PANEL_HISTORY, path, intermediate)
    assert [len(intermediate), hashlib.sha256(intermediate).hexdigest()] == inputs.PANEL_REFACTOR[path]['before']
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == inputs.PANEL_HISTORY[path]['before']
    assert inputs.before_panel_refactor(path, current) == previous


@pytest.mark.parametrize('path', tuple(inputs.PANEL_HISTORY))
@pytest.mark.parametrize('mutation', ('extra', 'same_size', 'newline', 'reverse', 'preimage', 'old'))
def test_panel_history_refuses_unknown_bytes_and_damaged_reverse_steps(path, mutation):
    current = at_refactor(path)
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
    raw = at_refactor(path)
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == [
        10073, '2061794fc1804a08d0dd8c99f79367ce8aa09037f0451a21340a44b223f933f4']
    previous = inputs._before_revision(inputs.PANEL_REFACTOR, path, raw)
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == inputs.PANEL_REFACTOR[path]['before']
    assert inputs.PANEL_REFACTOR[path]['before'] == [
        9783, '222cc1b53e03159cab7ca1bb73e89c5c31d65ca1f490152d84e489de323e838d']
