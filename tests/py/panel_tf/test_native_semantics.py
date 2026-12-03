"""Both sides of intentional script changes keep independent extraction facts."""
import copy
import hashlib
import json

import pytest

from python.formats import gdscript
from .native_semantics import ROOT, TRANSITIONS, historical_source
from .source_inputs import before_responsiveness


@pytest.mark.parametrize('path', TRANSITIONS)
def test_current_native_semantics_match_frozen_independent_reference(path):
    fact = TRANSITIONS[path]['after']
    # Preserve this exact intermediate acceptance; latest facts are independently
    # captured and checked in test_responsiveness_inputs, never rebound here.
    raw = before_responsiveness(path, (ROOT/path).read_bytes())
    assert (len(raw), hashlib.sha256(raw).hexdigest()) == (fact['bytes'], fact['sha256'])
    assert (raw.count(b'\n'), raw.count(b'\r\n')) == (fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {method: gdscript.method_connected(text, method)
        for method in fact['connected']} == fact['connected']


@pytest.mark.parametrize('path', TRANSITIONS)
def test_history_restores_original_manifest_and_every_raw_byte(path):
    originals = json.loads((ROOT/'fixtures/corpus/scene_model/t1_script_facts/manifest.json'
        ).read_bytes())['script_facts']
    fact = next(fact for fact in originals if fact['path'] == path)
    assert TRANSITIONS[path]['before'] == fact
    current = (ROOT/path).read_bytes()
    previous = historical_source(fact, current)
    assert (len(previous), hashlib.sha256(previous).hexdigest()) == (fact['bytes'], fact['sha256'])
    assert (previous.count(b'\n'), previous.count(b'\r\n')) == (fact['LF'], fact['CRLF'])


@pytest.mark.parametrize('path', TRANSITIONS)
@pytest.mark.parametrize('mutation', ['append', 'same-size', 'newline'])
def test_history_refuses_any_unproved_current_source_change(path, mutation):
    raw = (ROOT/path).read_bytes()
    if mutation == 'append':
        raw += b'X'
    elif mutation == 'same-size':
        raw = bytes([raw[0] ^ 1]) + raw[1:]
    else:
        old, new = (b'\r\n', b'\n') if b'\r\n' in raw else (b'\n', b'\r\n')
        raw = raw.replace(old, new, 1)
    with pytest.raises(ValueError, match='Unexpected source input'):
        historical_source(TRANSITIONS[path]['before'], raw)


@pytest.mark.parametrize('path', TRANSITIONS)
@pytest.mark.parametrize('field', ['bytes', 'sha256', 'handlers', 'connected'])
def test_history_refuses_rebound_original_fact(path, field):
    fact = copy.deepcopy(TRANSITIONS[path]['before'])
    fact[field] = None
    with pytest.raises(ValueError, match='original golden'):
        historical_source(fact, (ROOT/path).read_bytes())


@pytest.mark.parametrize('path', TRANSITIONS)
@pytest.mark.parametrize('mutation', ['hunk', 'preimage'])
def test_history_refuses_broken_reverse_proof(monkeypatch, path, mutation):
    spec = copy.deepcopy(TRANSITIONS[path])
    if mutation == 'hunk':
        spec['reverse'][0][2] += 'X'
    else:
        spec['before']['sha256'] = '0'*64
    monkeypatch.setitem(TRANSITIONS, path, spec)
    with pytest.raises(ValueError, match='Unexpected source preimage'):
        historical_source(spec['before'], (ROOT/path).read_bytes())


def test_semantic_deltas_are_exactly_the_reviewed_ui_changes():
    assert set(TRANSITIONS) == {'editor/native/'+name+'.gd' for name in (
        'agent_panel', 'agent_panel_part1', 'agent_start_screen', 'agent_updater')}
    for path, spec in TRANSITIONS.items():
        before, after = spec['before'], spec['after']
        removed = [name for name in before['handlers'] if name not in after['handlers']]
        assert not set(after['handlers']) - set(before['handlers'])
        if path.endswith(('agent_panel.gd', 'agent_panel_part1.gd')):
            assert removed == ['_on_live_input_toggled']
        elif path.endswith('agent_updater.gd'):
            assert removed == ['_on_check_completed', '_on_progress_tick', '_on_download_completed']
        else:
            assert not removed
        extra_signals = set(after['custom_signals']) - set(before['custom_signals'])
        assert extra_signals == ({'browser_setup_requested', 'loading_menu_requested'}
            if path.endswith('agent_start_screen.gd') else set())
        assert not set(before['custom_signals']) - set(after['custom_signals'])
        changed = {name for name in before['connected']
            if before['connected'][name] != after['connected'][name]}
        assert changed == (set(removed) if path.endswith(('agent_panel.gd', 'agent_updater.gd')) else set())
