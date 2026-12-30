"""T1 coverage extends inputs, not the accepted format semantics/corpus."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
BASE_PIN={'bytes':110763,'sha256':'1b8780f63d0433c5cd246da92d4f65059add772c8b29fd1606163d3100cd3ab5','LF':3590,'CRLF':0}

def test_native_script_fact_scope_and_frozen_manifest_are_exact():
    raw=(ROOT/'fixtures/corpus/scene_model/scene_deps/manifest.json').read_bytes()
    assert dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),LF=raw.count(b'\n'),CRLF=raw.count(b'\r\n'))==BASE_PIN
    base=json.loads(raw)
    extra=json.loads((ROOT/'fixtures/corpus/scene_model/t1_script_facts/manifest.json').read_bytes())
    assert extra['frozen_manifest_pin']==BASE_PIN
    assert extra['native_pin']['sha256']==base['reference']['files']['godot_tools/scene_deps.py']['sha256']
    assert extra['native_pin']['bytes']==19866
    known={row['path'] for row in base['script_facts']}
    expected={p.relative_to(ROOT).as_posix() for p in (ROOT/'editor').rglob('*.gd') if p.is_file()}-known
    paths=[row['path'] for row in extra['script_facts']]
    additions=json.loads((ROOT/'fixtures/corpus/scene_model/d122_script_facts/manifest.json').read_bytes())['script_facts']
    assert [row['path'] for row in additions]==['editor/native/agent_read_consent.gd']
    io=json.loads((ROOT/'fixtures/corpus/scene_model/d134_script_facts/manifest.json').read_bytes())['script_facts']
    assert [row['path'] for row in io]==['editor/core/project_file_io.gd']
    maintenance=json.loads((ROOT/'fixtures/corpus/scene_model/maintenance_script_facts/manifest.json').read_bytes())['script_facts']
    update=json.loads((ROOT/'fixtures/corpus/scene_model/responsiveness_script_facts/manifest.json').read_bytes())['script_facts']
    update=[row for row in update if row['path']=='editor/native/agent_update_launch.gd']
    assert [row['path'] for row in update]==['editor/native/agent_update_launch.gd']
    server=json.loads((ROOT/'fixtures/corpus/scene_model/server_launch_script_facts/manifest.json').read_bytes())['script_facts']
    assert {row['path'] for row in server}=={'editor/native/agent_server_link.gd',
        'editor/native/agent_server_launch.gd','editor/native/agent_navigation_link.gd',
        'editor/native/agent_panel_part3.gd'}
    release=json.loads((ROOT/'fixtures/corpus/scene_model/release_workflow_script_facts/manifest.json').read_bytes())['script_facts']
    assert {row['path'] for row in release}=={'editor/core/structural_overlay.gd',
        'editor/native/agent_panel_part2.gd','editor/core/scene_property_adapter.gd'}
    mcp=json.loads((ROOT/'fixtures/corpus/scene_model/mcp_release_script_facts/manifest.json').read_bytes())['script_facts']
    assert {row['path'] for row in mcp}=={'editor/native/agent_entry.gd',
        'editor/core/scene_property_adapter.gd','editor/native/agent_mcp_context.gd'}
    diagnostics=json.loads((ROOT/'fixtures/corpus/scene_model/mcp_diagnostics_script_facts/manifest.json').read_bytes())['script_facts']
    assert {row['path'] for row in diagnostics}=={'editor/native/agent_'+name+'.gd' for name in (
        'entry','mcp_context','diagnostic_logger','diagnostics_debugger','diagnostics_tree')}
    dock=json.loads((ROOT/'fixtures/corpus/scene_model/chat_dock_script_facts/manifest.json').read_bytes())['script_facts']
    assert sorted(row['path'] for row in dock)==['editor/native/'+name+'.gd' for name in (
        'AgentMessageCard','DiffPreviewCard','PlanChecklistCard','agent_card_scene','agent_chat_view','agent_panel')]
    instructions=json.loads((ROOT/'fixtures/corpus/scene_model/mcp_instructions_script_facts/manifest.json').read_bytes())['script_facts']
    assert [row['path'] for row in instructions]==['editor/native/agent_entry.gd','editor/native/agent_instructions.gd']
    panel=json.loads((ROOT/'fixtures/corpus/scene_model/panel_refactor_script_facts/manifest.json').read_bytes())['script_facts']
    assert {row['path'] for row in panel}=={'editor/native/agent_panel_request_state.gd',
        'editor/native/agent_panel_rollback.gd'}
    replies=json.loads((ROOT/'fixtures/corpus/scene_model/panel_replies_script_facts/manifest.json').read_bytes())['script_facts']
    assert [row['path'] for row in replies]==['editor/native/agent_panel_'+name+'.gd' for name in (
        'plan_replies', 'preview', 'rename_replies', 'transactions')]
    pending=json.loads((ROOT/'fixtures/corpus/scene_model/panel_pending_script_facts/manifest.json').read_bytes())['script_facts']
    assert [row['path'] for row in pending]==['editor/native/agent_panel_pending.gd']
    later={row['path'] for row in additions+io+maintenance+update+server+release+mcp+diagnostics+dock+instructions+panel+replies+pending}-set(paths)
    assert len(paths)==len(set(paths))==36 and set(paths)==expected-later and not set(paths)&known
