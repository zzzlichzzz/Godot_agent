"""Non-root Node ports and ordinary exported NodePaths over the real MCP boundary."""
import json

import pytest

from tests.py.live.test_mcp_feedback import call, ok, physical
from tests.py.live.test_mcp_saved_resource_links import resource_mcp
from tests.py.live.test_mcp_scene_composition import _apply, _edit, _undo
from tests.py.live.test_mcp_scene_ports import HUD, _bind


pytestmark = pytest.mark.needs_live


def _project(project, annotation, *, port='@export var edit_store_node: Node', existing_child=True):
    marker = project.parent / 'original-code-ran'
    source = ('extends Node\n' + port + '\n' + annotation +
              '\nstatic var canary = FileAccess.open(' + json.dumps(marker.as_posix()) + ', FileAccess.WRITE)\n').encode()
    (project / 'coordinator.gd').write_bytes(source)
    (project / 'assembly.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="Script" path="res://coordinator.gd" id="1"]\n'
        b'[node name="Assembly" type="Node3D"]\n[node name="GeneratedWorld" type="Node" parent="."]\n'
        b'script = ExtResource("1")\n' +
        (b'[node name="TerrainEdits" type="Node" parent="GeneratedWorld"]\n' if existing_child else b'') +
        b'[node name="OtherEdits" type="Node" parent="GeneratedWorld"]\n')
    return marker, source


def test_wrong_node_port_path_has_actionable_diagnostics(resource_mcp):
    client, project = resource_mcp
    marker, _ = _project(project, '')
    before = physical(project)
    refusal = call(client, 'assistant_plan', action=dict(action='edit_scene', scene='res://assembly.tscn',
                   operations=[_bind('edit_store_node', 'TerrainEdits', node='GeneratedWorld')]))
    assert refusal['details']['native_code'] == 'invalid_target'
    assert 'GeneratedWorld/TerrainEdits' in refusal['message'] and 'от корня' in refusal['hint']
    assert 'свойство или его владелец' not in refusal['message']
    assert physical(project) == before and not marker.exists()
    plan = _edit(client, _bind('edit_store_node', 'GeneratedWorld/TerrainEdits', node='GeneratedWorld'))
    assert 'edit_store_node = NodePath("TerrainEdits")' in plan['diffs'][0]['after']
    receipt = _apply(client, project, plan, before)
    _undo(client, project, plan, receipt, before)


@pytest.mark.parametrize('annotation', [
    '@export var store_path: NodePath = ^"TerrainEdits"',
    '@export_node_path("Node") var store_path: NodePath = ^"TerrainEdits"',
], ids=['plain', 'annotated'])
def test_nodepath_export_remains_a_value_not_a_node_port(resource_mcp, annotation):
    client, project = resource_mcp
    marker, source = _project(project, annotation)
    before = physical(project)
    operations = [_bind('edit_store_node', 'GeneratedWorld/TerrainEdits', node='GeneratedWorld'),
                  _bind('store_path', 'OtherEdits', node='GeneratedWorld')]
    plan = _edit(client, *operations)
    after = plan['diffs'][0]['after']
    assert 'edit_store_node = NodePath("TerrainEdits")' in after and 'store_path = NodePath("OtherEdits")' in after
    assert 'node_paths=PackedStringArray("edit_store_node")' in after
    assert physical(project) == before and not marker.exists()
    ok(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=False)
    assert physical(project) == before
    plan = _edit(client, *operations)
    (project / 'coordinator.gd').write_bytes(source + b'\n')
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)['kind'] == 'stale_plan'
    (project / 'coordinator.gd').write_bytes(source)
    plan = _edit(client, *operations)
    receipt = _apply(client, project, plan, before)
    saved = physical(project)
    repeated = _edit(client, HUD)
    assert 'store_path = NodePath("OtherEdits")' in repeated['diffs'][0]['after']
    hud_receipt = _apply(client, project, repeated, saved)
    _undo(client, project, repeated, hud_receipt, saved)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()


@pytest.mark.parametrize(('declaration', 'destination', 'node_port'), [
    ('@export var edit_store_node: Node', 'GeneratedWorld/TerrainEdits', True),
    ('@export var edit_store_node: NodePath', 'TerrainEdits', False),
    ('@export_node_path("Node") var edit_store_node: NodePath', 'TerrainEdits', False),
], ids=['node', 'nodepath', 'annotated-nodepath'])
def test_create_and_bind_direct_child_export(resource_mcp, declaration, destination, node_port):
    client, project = resource_mcp
    marker, _ = _project(project, '', port=declaration, existing_child=False)
    before = physical(project)
    plan = _edit(client, dict(op='add_node', parent='GeneratedWorld', name='TerrainEdits', type='Node'),
                 _bind('edit_store_node', destination, node='GeneratedWorld'))
    after = plan['diffs'][0]['after']
    assert 'edit_store_node = NodePath("TerrainEdits")' in after
    assert ('node_paths=PackedStringArray("edit_store_node")' in after) is node_port
    assert physical(project) == before and not marker.exists()
    receipt = _apply(client, project, plan, before)
    composed = physical(project)
    repeat = _edit(client, HUD)
    assert 'edit_store_node = NodePath("TerrainEdits")' in repeat['diffs'][0]['after']
    repeated = _apply(client, project, repeat, composed)
    _undo(client, project, repeat, repeated, composed)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()
