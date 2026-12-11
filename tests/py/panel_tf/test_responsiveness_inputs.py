"""New independent facts and an exact outer proof; old captures remain read-only."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from python.formats import gdscript
from tests.py.frozen_capture_sources import read_source
from .source_inputs import (DEVELOPMENT_MODELING, RESPONSIVENESS, SERVER_LAUNCH,
    before_development_modeling, before_responsiveness, before_server_launch)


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
    raw = (ROOT/path).read_bytes()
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
        before_responsiveness(path, raw)


def test_development_capture_is_reproducible_from_frozen_git_and_independent_reference():
    import subprocess
    from tools.capture_development_responsiveness import capture
    revisions, modeling, manifest = capture(lambda commit, path: subprocess.check_output(
        ['git', 'show', commit+':'+path], cwd=ROOT), lambda path: (ROOT/path).read_bytes())
    assert revisions == RESPONSIVENESS
    assert modeling == DEVELOPMENT_MODELING
    assert manifest == MANIFEST


def test_capture_is_reproducible_from_frozen_git_and_independent_reference():
    from tools.capture_responsiveness_inputs import capture
    def release_current(path):
        raw = before_server_launch(path, (ROOT/path).read_bytes())
        if path == 'editor/native/agent_entry.gd':
            raw = before_development_modeling(path, before_responsiveness(path, (ROOT/path).read_bytes()))
            old = b'send_btn.size_flags_vertical = Control.SIZE_SHRINK_END'
            assert raw.count(old) == 1
            raw = raw.replace(old, b'send_btn.size_flags_vertical = Control.SIZE_FILL', 1)
        return raw
    revisions, manifest = capture(read_source, release_current)
    # Canonical JSON of the two original captures at frozen release 6c2ad1df.
    # Check their entire contents, independently of our development additions.
    raw = json.dumps([revisions, manifest], ensure_ascii=False, sort_keys=True,
                     separators=(',', ':')).encode('utf-8')
    assert hashlib.sha256(raw).hexdigest() == 'c24efa562482ccda38d29f8bae686955e118a53beabf579b48ac36127883e636'


@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'reverse', 'preimage'])
def test_development_modeling_preimage_fails_closed(mutation, monkeypatch):
    path = 'editor/native/agent_entry.gd'
    raw = before_responsiveness(path, (ROOT/path).read_bytes())
    spec = copy.deepcopy(DEVELOPMENT_MODELING)
    if mutation == 'append':
        raw += b'X'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    elif mutation == 'newline':
        raw = raw.replace(b'\n', b'\r\n', 1)
    elif mutation == 'reverse':
        spec[path]['reverse'][0][2] += 'X'
    else:
        spec[path]['before'][1] = '0'*64
    monkeypatch.setitem(DEVELOPMENT_MODELING, path, spec[path])
    with pytest.raises(ValueError, match='Unexpected source (input|preimage)'):
        before_development_modeling(path, raw)


@pytest.mark.parametrize('path', DEVELOPMENT_MODELING)
def test_development_modeling_overlay_reverses_to_release_baseline(path):
    current = before_responsiveness(path, (ROOT/path).read_bytes())
    previous = before_development_modeling(path, current)
    assert [len(current), hashlib.sha256(current).hexdigest()] == DEVELOPMENT_MODELING[path]['after']
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == DEVELOPMENT_MODELING[path]['before']


@pytest.mark.parametrize('fact', LAUNCH_MANIFEST['script_facts'], ids=lambda fact: fact['path'])
def test_server_launch_current_facts_match_independent_reference(fact):
    raw = (ROOT/fact['path']).read_bytes()
    assert [len(raw), hashlib.sha256(raw).hexdigest()] == [fact['bytes'], fact['sha256']]
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {name: gdscript.method_connected(text, name) for name in fact['connected']} == fact['connected']


@pytest.mark.parametrize('path', SERVER_LAUNCH)
@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline', 'reverse', 'preimage'])
def test_server_launch_outer_proof_fails_closed(path, mutation, monkeypatch):
    raw = (ROOT/path).read_bytes()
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
        before_server_launch(path, raw)


def test_server_launch_capture_is_reproducible_from_frozen_git_and_independent_reference():
    from tools.capture_server_launch_inputs import capture
    revisions, manifest = capture(read_source, lambda path: (ROOT/path).read_bytes())
    assert revisions == SERVER_LAUNCH
    assert manifest == LAUNCH_MANIFEST


@pytest.mark.parametrize('path', ['editor/native/agent_entry.gd', 'editor/native/agent_server.gd',
    'editor/native/modeling/actions.gd', 'editor/native/graphics/client.gd',
    'editor/core/modeling_scene_io.gd', 'editor/native/modeling/inspector.gd',
    'editor/native/resource_links.gd', 'editor/native/modeling/viewport.gd',
    'editor/native/modeling/publication.gd'])
def test_capture_rejects_unreviewed_development_source(path):
    import subprocess
    from tools.capture_development_responsiveness import capture
    with pytest.raises(ValueError, match='(differs|drifted)'):
        capture(lambda commit, name: subprocess.check_output(['git', 'show', commit+':'+name], cwd=ROOT),
            lambda name: (ROOT/name).read_bytes() + (b'X' if name == path else b''))
