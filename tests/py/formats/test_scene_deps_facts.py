"""Native extraction on every captured script; changed scripts retain both versions."""
import hashlib
import json
from pathlib import Path
import pytest
from python.formats import gdscript,tscn
from tests.py.release_0121_revision import before_0121
from tests.py.panel_tf.native_semantics import historical_source
from tests.py.panel_tf.source_inputs import CHAT_DOCK, CLASSDB, FILE_WALK, OVERLAY_TREE, _before_revision, before_updater
from tests.py.mcp_release_revision import before_diagnostics, before_instructions, before_panel_refactor

ROOT=Path(__file__).resolve().parents[3]
MANIFEST=json.loads((ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes())
MANIFEST['script_facts'] += json.loads((ROOT/'fixtures/corpus/scene_model/t1_script_facts/manifest.json').read_bytes())['script_facts']
MANIFEST['script_facts'] += json.loads((ROOT/'fixtures/corpus/scene_model/d122_script_facts/manifest.json').read_bytes())['script_facts']
MANIFEST['script_facts'] += json.loads((ROOT/'fixtures/corpus/scene_model/d134_script_facts/manifest.json').read_bytes())['script_facts']
MANIFEST['script_facts'] += json.loads((ROOT/'fixtures/corpus/scene_model/maintenance_script_facts/manifest.json').read_bytes())['script_facts']
MANIFEST['script_facts'] += [fact for fact in json.loads((ROOT/
    'fixtures/corpus/scene_model/responsiveness_script_facts/manifest.json').read_bytes())['script_facts']
    if fact['path'] == 'editor/native/agent_update_launch.gd']
MANIFEST['script_facts'] += json.loads((ROOT/
    'fixtures/corpus/scene_model/panel_refactor_script_facts/manifest.json').read_bytes())['script_facts']
MANIFEST['script_facts'] += json.loads((ROOT/
    'fixtures/corpus/scene_model/panel_replies_script_facts/manifest.json').read_bytes())['script_facts']
MANIFEST['script_facts'] += json.loads((ROOT/
    'fixtures/corpus/scene_model/panel_pending_script_facts/manifest.json').read_bytes())['script_facts']
SERVER_LAUNCH_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/server_launch_script_facts/manifest.json').read_bytes())['script_facts']
RELEASE_WORKFLOW_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/release_workflow_script_facts/manifest.json').read_bytes())['script_facts']
UPDATER_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/updater_script_facts/manifest.json').read_bytes())['script_facts']
MCP_RELEASE_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/mcp_release_script_facts/manifest.json').read_bytes())['script_facts']
DIAGNOSTIC_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/mcp_diagnostics_script_facts/manifest.json').read_bytes())['script_facts']
INSTRUCTION_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/mcp_instructions_script_facts/manifest.json').read_bytes())['script_facts']
CHAT_DOCK_FACTS=json.loads((ROOT/
    'fixtures/corpus/scene_model/chat_dock_script_facts/manifest.json').read_bytes())['script_facts']


@pytest.mark.parametrize('path', CHAT_DOCK)
def test_chat_dock_revision_rejects_drift(path):
    raw = before_panel_refactor(path, (ROOT / path).read_bytes())
    assert _before_revision(CHAT_DOCK, path, raw) != raw
    with pytest.raises(ValueError, match='source input'):
        _before_revision(CHAT_DOCK, path, raw + b' ')
    with pytest.raises(ValueError, match='source preimage'):
        _before_revision({path: dict(CHAT_DOCK[path], reverse=[])}, path, raw)


@pytest.mark.parametrize('fact',MANIFEST['script_facts'],ids=lambda c:c['path'])
def test_handlers_and_code_facts_differential_all_gd(fact):
    raw=(ROOT/fact['path']).read_bytes()
    if [len(raw), hashlib.sha256(raw).hexdigest()] != [fact['bytes'], fact['sha256']]:
        raw=historical_source(fact,raw)
    assert len(raw)==fact['bytes'] and hashlib.sha256(raw).hexdigest()==fact['sha256']
    source=raw.decode('utf-8',errors='replace').replace('\r\n','\n').replace('\r','\n')
    assert gdscript.handlers(source)==fact['handlers']
    assert sorted(gdscript.custom_signals(source))==fact['custom_signals']
    assert {m:gdscript.method_connected(source,m) for m in fact['connected']}==fact['connected']


@pytest.mark.parametrize('path', ['editor/core/project_file_io.gd', 'editor/native/agent_api_export.gd',
                                  'editor/core/structural_overlay.gd'])
def test_outer_revision_preserves_script_facts_and_rejects_drift(path):
    overlay = path == 'editor/core/structural_overlay.gd'
    if overlay:
        revision, facts = OVERLAY_TREE, RELEASE_WORKFLOW_FACTS
    else:
        revision, facts = CLASSDB, MANIFEST['script_facts']
    fact = next(f for f in facts if f['path'] == path)
    raw = (ROOT / path).read_bytes()
    revision_input = before_0121(path, raw) if overlay else _before_revision(FILE_WALK, path, raw)
    if path == 'editor/core/project_file_io.gd':
        assert set(FILE_WALK) == {path} and FILE_WALK[path]['before'] == CLASSDB[path]['after']
        assert raw != revision_input
        with pytest.raises(ValueError, match='source preimage'):
            _before_revision({path: dict(FILE_WALK[path], reverse=[])}, path, raw)
    before = _before_revision(revision, path, revision_input)
    assert [len(before), hashlib.sha256(before).hexdigest()] == [fact['bytes'], fact['sha256']]
    assert b'\r' not in raw
    source = raw.decode('utf-8')
    assert gdscript.handlers(source) == fact['handlers']
    assert sorted(gdscript.custom_signals(source)) == fact['custom_signals']
    assert {m: gdscript.method_connected(source, m) for m in fact['connected']} == fact['connected']
    for changed in (raw.replace(b'\n', b'\r\n'), b'!' + raw[1:]):
        if overlay:
            with pytest.raises(ValueError, match='release source endpoint'):
                before_0121(path, changed)
        elif path in FILE_WALK:
            with pytest.raises(ValueError, match='source input'):
                _before_revision(FILE_WALK, path, changed)
        else:
            with pytest.raises(ValueError, match='source input'):
                _before_revision(revision, path, changed)
        with pytest.raises(ValueError, match='source input'):
            _before_revision(revision, path, revision_input + b' ')
    with pytest.raises(ValueError, match='source preimage'):
        _before_revision({path: dict(revision[path], reverse=[])}, path, revision_input)


@pytest.mark.parametrize('fact',RELEASE_WORKFLOW_FACTS,ids=lambda c:c['path'])
def test_current_release_workflow_has_independent_extraction_acceptance(fact):
    raw=before_updater(fact['path'],(ROOT/fact['path']).read_bytes())
    assert len(raw)==fact['bytes'] and hashlib.sha256(raw).hexdigest()==fact['sha256']
    assert raw.count(b'\n')==fact['LF'] and raw.count(b'\r\n')==fact['CRLF']
    source=raw.decode('utf-8',errors='replace').replace('\r\n','\n').replace('\r','\n')
    assert gdscript.handlers(source)==fact['handlers']
    assert sorted(gdscript.custom_signals(source))==fact['custom_signals']
    assert {m:gdscript.method_connected(source,m) for m in fact['connected']}==fact['connected']


@pytest.mark.parametrize('fact',UPDATER_FACTS + CHAT_DOCK_FACTS,ids=lambda c:c['path'])
def test_current_updater_has_independent_extraction_acceptance(fact):
    raw=before_panel_refactor(fact['path'], (ROOT/fact['path']).read_bytes())
    assert len(raw)==fact['bytes'] and hashlib.sha256(raw).hexdigest()==fact['sha256']
    assert raw.count(b'\n')==fact['LF'] and raw.count(b'\r\n')==fact['CRLF']
    source=raw.decode('utf-8',errors='replace').replace('\r\n','\n').replace('\r','\n')
    assert gdscript.handlers(source)==fact['handlers']
    assert sorted(gdscript.custom_signals(source))==fact['custom_signals']
    assert {m:gdscript.method_connected(source,m) for m in fact['connected']}==fact['connected']


@pytest.mark.parametrize('fact', MCP_RELEASE_FACTS + DIAGNOSTIC_FACTS + INSTRUCTION_FACTS, ids=lambda c:c['path'])
def test_current_mcp_release_has_independent_extraction_acceptance(fact):
    raw=(ROOT/fact['path']).read_bytes()
    if fact in MCP_RELEASE_FACTS:
        raw=before_diagnostics(fact['path'],raw)
    elif fact in DIAGNOSTIC_FACTS:
        raw=before_instructions(fact['path'],raw)
    elif fact in INSTRUCTION_FACTS:
        raw=before_panel_refactor(fact['path'],raw)
    assert len(raw)==fact['bytes'] and hashlib.sha256(raw).hexdigest()==fact['sha256']
    assert raw.count(b'\n')==fact['LF'] and raw.count(b'\r\n')==fact['CRLF']
    source=raw.decode('utf-8',errors='replace').replace('\r\n','\n').replace('\r','\n')
    assert gdscript.handlers(source)==fact['handlers']
    assert sorted(gdscript.custom_signals(source))==fact['custom_signals']
    assert {m:gdscript.method_connected(source,m) for m in fact['connected']}==fact['connected']


@pytest.mark.parametrize('fact',MANIFEST['format_facts'],ids=lambda c:repr(c['text']))
def test_literal_regex_quirks_not_semantic_improvements(fact):
    assert gdscript.handlers(fact['text'])==fact['handlers']
    assert sorted(gdscript.custom_signals(fact['text']))==fact['custom_signals']
    assert {m:gdscript.method_connected(fact['text'],m) for m in fact['connected']}==fact['connected']


@pytest.mark.parametrize('fact',MANIFEST['snake_cases'],ids=lambda c:c['name'])
def test_native_to_snake(fact):
    assert tscn.to_snake(fact['name'])==fact['expect']


@pytest.mark.parametrize('fact',MANIFEST['scene_facts'],ids=lambda c:repr(c['text']))
def test_native_coarse_scene_reference_even_in_comments(fact):
    assert tscn.method_referenced(fact['text'],fact['method'])==fact['method_referenced']
    assert tscn.script_referenced(fact['text'],fact['path'])==fact['script_referenced']


def test_capture_covers_every_current_required_gd():
    paths={p.relative_to(ROOT).as_posix() for base in
           (ROOT/'editor',ROOT/'fixtures/projects',ROOT/'fixtures/corpus/scene_model/connections',
            ROOT/'fixtures/corpus/scene_model/scene_deps') for p in base.rglob('*.gd') if p.is_file() and not p.relative_to(ROOT).as_posix().startswith('fixtures/projects/corpus/editing/paths_preview/')}
    captured={f['path'] for f in (*MANIFEST['script_facts'],*SERVER_LAUNCH_FACTS,*RELEASE_WORKFLOW_FACTS,
                                  *UPDATER_FACTS,*MCP_RELEASE_FACTS,*DIAGNOSTIC_FACTS,*CHAT_DOCK_FACTS,*INSTRUCTION_FACTS)}
    assert paths==captured
