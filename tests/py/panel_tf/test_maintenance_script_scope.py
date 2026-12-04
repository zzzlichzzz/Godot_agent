"""Additional inputs use the frozen native oracle; old captures stay untouched."""
import hashlib
import json
from pathlib import Path

import pytest

from python.formats import gdscript
from tests.py.panel_tf.source_inputs import before_server_launch


ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / 'fixtures/corpus/scene_model'
CAPTURE = json.loads((CORPUS / 'maintenance_script_facts/manifest.json').read_bytes())
PATHS = {'editor/native/' + name + '.gd' for name in (
    'agent_browser_setup', 'agent_navigation_link', 'agent_release_notes',
    'agent_update_offer', 'linux_setup_process')}


def test_additional_scope_has_exact_identities_and_independent_native_reference():
    frozen = json.loads((CORPUS / 'scene_deps/manifest.json').read_bytes())
    assert CAPTURE['reference'] == {
        'commit': frozen['reference']['commit'],
        'path': 'godot_agent/python/godot_tools/scene_deps.py',
        **frozen['reference']['files']['godot_tools/scene_deps.py']}
    assert CAPTURE['source_commit'] == '8a57a23f4c562e47750797d4b7c8977e30b15fee'
    paths = [row['path'] for row in CAPTURE['script_facts']]
    assert len(paths) == len(set(paths)) == 5 and set(paths) == PATHS
    original = {row['path'] for name in (
        'scene_deps', 't1_script_facts', 'd122_script_facts', 'd134_script_facts')
        for row in json.loads((CORPUS / name / 'manifest.json').read_bytes())['script_facts']}
    assert not set(paths) & original


@pytest.mark.parametrize('fact', CAPTURE['script_facts'], ids=lambda fact: fact['path'])
def test_additional_script_facts_match_pinned_native_capture(fact):
    raw = (ROOT / fact['path']).read_bytes()
    raw = before_server_launch(fact['path'], raw)
    assert (len(raw), hashlib.sha256(raw).hexdigest(), raw.count(b'\n'), raw.count(b'\r\n')) == (
        fact['bytes'], fact['sha256'], fact['LF'], fact['CRLF'])
    text = raw.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    assert gdscript.handlers(text) == fact['handlers']
    assert sorted(gdscript.custom_signals(text)) == fact['custom_signals']
    assert {method: gdscript.method_connected(text, method) for method in fact['connected']} == fact['connected']
