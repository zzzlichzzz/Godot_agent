"""MCP acceptance adds proofs, not rewritten historical goldens or looser guards."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from python.formats import gdscript
from tests.py.frozen_capture_sources import read_source
from tests.py import mcp_release_revision as revision
from tools import capture_mcp_release_inputs as capture_tool


ROOT = Path(__file__).resolve().parents[3]
FACTS = json.loads((ROOT / 'fixtures/corpus/scene_model/mcp_release_script_facts/manifest.json').read_bytes())


@pytest.mark.parametrize('path', capture_tool.PINS)
def test_mcp_source_reaches_the_unchanged_release_baseline_without_git(path, monkeypatch):
    import subprocess

    def forbidden(*args, **kwargs):
        raise AssertionError('Source reconstruction must not invoke Git or a process')

    monkeypatch.setattr(subprocess, 'run', forbidden)
    monkeypatch.setattr(subprocess, 'check_output', forbidden)
    current = (ROOT / path).read_bytes()
    previous = revision.before_mcp_release(path, current)
    assert [len(previous), hashlib.sha256(previous).hexdigest()] == capture_tool.PINS[path]
    assert read_source(capture_tool.BASE, path) == previous


@pytest.mark.parametrize('path', capture_tool.PINS)
@pytest.mark.parametrize('mutation', ('extra', 'same-size', 'newline', 'hunk', 'preimage', 'old'))
def test_mcp_proof_refuses_unknown_bytes_and_damaged_reverse_steps(path, mutation, monkeypatch):
    current = (ROOT / path).read_bytes()
    spec = copy.deepcopy(revision.REVISIONS[path])
    if mutation == 'extra':
        current += b'# unrelated\n'
    elif mutation == 'same-size':
        current = bytes([current[0] ^ 1]) + current[1:]
    elif mutation == 'newline':
        current = current.replace(b'\n', b'\r\n', 1)
    elif mutation == 'hunk':
        spec['reverse'][0][2] += '# unrelated\n'
    elif mutation == 'preimage':
        spec['before'][1] = '0' * 64
    else:
        current = revision.before_mcp_release(path, current)
    monkeypatch.setitem(revision.REVISIONS, path, spec)
    with pytest.raises(ValueError, match='endpoint|preimage'):
        revision.before_mcp_release(path, current)


def test_capture_reproduces_the_four_transitions_and_independent_facts():
    transitions, facts = capture_tool.capture(read_source, lambda path: revision.before_diagnostics(
        path, (ROOT / path).read_bytes()))
    assert transitions == revision.REVISIONS and facts == FACTS
    assert set(transitions) == set(capture_tool.PINS)
    assert {row['path'] for row in facts['script_facts']} == {
        path for path in capture_tool.PINS if path.endswith('.gd')} | {capture_tool.ADDED}


@pytest.mark.parametrize('which', ('baseline', 'reference'))
def test_capture_refuses_drifted_baseline_or_independent_extractor(which):
    def changed(commit, path):
        raw = read_source(commit, path)
        return raw + b'\n' if (commit == capture_tool.BASE) == (which == 'baseline') else raw

    with pytest.raises(ValueError):
        capture_tool.capture(changed, lambda path: (ROOT / path).read_bytes())


@pytest.mark.parametrize('fact', FACTS['script_facts'], ids=lambda fact: fact['path'])
def test_current_native_facts_match_the_independent_frozen_extractor(fact):
    raw = revision.before_diagnostics(fact['path'], (ROOT / fact['path']).read_bytes())
    assert (len(raw), hashlib.sha256(raw).hexdigest()) == (fact['bytes'], fact['sha256'])
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {name: gdscript.method_connected(text, name) for name in fact['connected']} == fact['connected']


def test_unrelated_bytes_are_never_normalized():
    raw = b'untouched\r\n'
    assert revision.before_mcp_release('other.py', raw) is raw


@pytest.mark.parametrize('path', revision.DIAGNOSTICS)
def test_diagnostics_bridge_reaches_the_exact_mcp_endpoint(path, monkeypatch):
    raw = (ROOT / path).read_bytes()
    old = revision.before_diagnostics(path, raw)
    expected = revision.REVISIONS.get(path, {}).get('after')
    if path == capture_tool.ADDED:
        fact = next(row for row in FACTS['script_facts'] if row['path'] == path)
        expected = [fact['bytes'], fact['sha256']]
    assert capture_tool.identity(old) == expected
    for altered in (raw + b'x', raw.replace(b'\n', b'\r\n', 1), old):
        with pytest.raises(ValueError, match='endpoint'):
            revision.before_diagnostics(path, altered)
    spec = copy.deepcopy(revision.DIAGNOSTICS[path])
    spec['reverse'][0][2] += 'drift'
    monkeypatch.setitem(revision.DIAGNOSTICS, path, spec)
    with pytest.raises(ValueError, match='preimage'):
        revision.before_diagnostics(path, raw)


def test_diagnostics_facts_match_the_independent_pinned_extractor():
    path = ROOT / 'fixtures/corpus/scene_model/mcp_diagnostics_script_facts/manifest.json'
    pin = json.loads((ROOT / 'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())['reference']['files']['godot_tools/scene_deps.py']
    native = capture_tool.load_reference(read_source(capture_tool.REFERENCE_COMMIT, capture_tool.REFERENCE_PATH), pin)
    for fact in json.loads(path.read_bytes())['script_facts']:
        previous = revision.before_instructions(fact['path'], (ROOT / fact['path']).read_bytes())
        assert capture_tool.extract(native, fact['path'], previous, ()) == fact


def test_instructions_entry_reverses_only_its_additions_and_refuses_drift(monkeypatch):
    path = 'editor/native/agent_entry.gd'
    assert set(revision.INSTRUCTIONS) == {path}
    current = (ROOT / path).read_bytes()
    old = revision.before_instructions(path, current)
    assert capture_tool.identity(old) == revision.DIAGNOSTICS[path]['after']
    assert old.count(b'\r\n') == current.count(b'\r\n')
    spec = revision.INSTRUCTIONS[path]
    assert all(previous == '' for _, _, previous in spec['reverse'])
    for altered in (current + b' ', current.replace(b'303', b'304', 1), old):
        with pytest.raises(ValueError, match='endpoint'):
            revision.before_instructions(path, altered)
    monkeypatch.setitem(revision.INSTRUCTIONS, path, dict(spec, reverse=spec['reverse'][:-1]))
    with pytest.raises(ValueError, match='preimage'):
        revision.before_instructions(path, current)


def test_instructions_facts_match_the_independent_pinned_extractor():
    model = ROOT / 'fixtures/corpus/scene_model'
    data = json.loads((model / 'mcp_instructions_script_facts/manifest.json').read_bytes())
    pin = json.loads((model / 'scene_deps/manifest.json').read_bytes())['reference']['files']['godot_tools/scene_deps.py']
    native = capture_tool.load_reference(read_source(capture_tool.REFERENCE_COMMIT, capture_tool.REFERENCE_PATH), pin)
    assert data['script_facts'] == [capture_tool.extract(native, name,
                                    revision.before_panel_refactor(name, (ROOT / name).read_bytes()), ())
                                    for name in ('editor/native/agent_entry.gd', 'editor/native/agent_instructions.gd')]
