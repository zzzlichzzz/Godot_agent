"""New independent facts and an exact outer proof; old captures remain read-only."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from python.formats import gdscript
from tests.py.frozen_capture_sources import read_source
from .source_inputs import (
    RESPONSIVENESS, SERVER_LAUNCH, _before_revision, before_panel_refactor,
    before_release_workflow, before_server_launch,
)


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = json.loads((ROOT/
    'fixtures/corpus/scene_model/responsiveness_script_facts/manifest.json').read_bytes())
LAUNCH_MANIFEST = json.loads((ROOT/
    'fixtures/corpus/scene_model/server_launch_script_facts/manifest.json').read_bytes())


@pytest.mark.parametrize('fact', MANIFEST['script_facts'], ids=lambda fact: fact['path'])
def test_current_facts_match_independently_pinned_reference(fact):
    # The saved responsiveness capture is the intermediate 6c2ad1d layer for
    # files that received a later launch or updater overlay.
    raw = before_server_launch(fact['path'], (ROOT/fact['path']).read_bytes())
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == [fact['bytes'], fact['sha256']]
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {name: gdscript.method_connected(text, name) for name in fact['connected']} == fact['connected']


@pytest.mark.parametrize('path', RESPONSIVENESS)
@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'reverse', 'preimage'])
def test_outer_proof_fails_closed_on_any_unreviewed_change(path, mutation, monkeypatch):
    # Mutate this historical layer, not a later endpoint with its own strict proof.
    raw = before_server_launch(path, (ROOT/path).read_bytes())
    spec = copy.deepcopy(RESPONSIVENESS[path])
    if mutation == 'append':
        raw += b'X'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'reverse':
        spec['reverse'][0][2] += 'X'
    else:
        spec['before'][1] = '0'*64
    monkeypatch.setitem(RESPONSIVENESS, path, spec)
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        _before_revision(RESPONSIVENESS, path, raw)


def test_capture_is_reproducible_from_frozen_git_and_independent_reference():
    from tools.capture_responsiveness_inputs import capture
    revisions, manifest = capture(read_source, lambda path: before_server_launch(path,
            (ROOT/path).read_bytes()))
    assert revisions == RESPONSIVENESS
    assert manifest == MANIFEST


@pytest.mark.parametrize('fact', LAUNCH_MANIFEST['script_facts'], ids=lambda fact: fact['path'])
def test_server_launch_current_facts_match_independent_reference(fact):
    raw = before_panel_refactor(fact['path'], (ROOT/fact['path']).read_bytes())
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == [fact['bytes'], fact['sha256']]
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {name: gdscript.method_connected(text, name) for name in fact['connected']} == fact['connected']


@pytest.mark.parametrize('path', SERVER_LAUNCH)
@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'reverse', 'preimage'])
def test_server_launch_outer_proof_fails_closed(path, mutation, monkeypatch):
    raw = before_release_workflow(path, (ROOT/path).read_bytes())
    spec = copy.deepcopy(SERVER_LAUNCH[path])
    if mutation == 'append':
        raw += b'X'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'reverse':
        spec['reverse'][0][2] += 'X'
    else:
        spec['before'][1] = '0'*64
    monkeypatch.setitem(SERVER_LAUNCH, path, spec)
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        _before_revision(SERVER_LAUNCH, path, raw)


def test_server_launch_capture_is_reproducible_from_frozen_git_and_independent_reference():
    from tools.capture_server_launch_inputs import capture
    revisions, manifest = capture(read_source, lambda path: before_panel_refactor(path,
            (ROOT/path).read_bytes()))
    assert revisions == SERVER_LAUNCH
    assert manifest == LAUNCH_MANIFEST
