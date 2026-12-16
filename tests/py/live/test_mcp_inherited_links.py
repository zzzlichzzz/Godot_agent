"""Real scene serialization: keep inherited links, their actual type and saved scalar overrides."""
import json
import re

import pytest

from tests.py.live.test_mcp_feedback import call, mcp, physical
from tests.py.live.test_mcp_scene_composition import ROOT, _apply, _edit, _links, _place, _undo
from tests.py.live.test_mcp_scene_ports import HUD, _bind, _refusal


pytestmark = pytest.mark.needs_live
BASE = 'uid://bc0srd1urk0p8'
DERIVED = 'uid://du7ism4rfbd8h'


def _family(project):
    marker = project.parent / 'original-script-executed'
    (project / 'unit.gd').write_text(
        '@tool\nextends Node3D\n@export var speed: float = 3.0\n@export var enabled := true\n'
        '@export var count: int = 1\n'
        f'static var sentinel = FileAccess.open({json.dumps(marker.as_posix())}, FileAccess.WRITE)\n',
        encoding='utf-8')
    (project / 'base.tscn').write_text(
        f'[gd_scene format=3 uid="{BASE}"]\n'
        '[ext_resource type="Script" path="res://unit.gd" id="1"]\n'
        '[node name="Base" type="Node3D"]\nscript = ExtResource("1")\n'
        '[node name="Interior" type="Node3D" parent="."]\n', encoding='utf-8')
    (project / 'derived.tscn').write_text(
        f'[gd_scene format=3 uid="{DERIVED}"]\n'
        f'[ext_resource type="PackedScene" uid="{BASE}" path="res://base.tscn" id="2"]\n'
        '[node name="Derived" instance=ExtResource("2")]\n', encoding='utf-8')
    return marker


def _stale(client, project, plan, dependency):
    path = project / dependency
    original = path.read_bytes()
    path.write_bytes(original + b'\n')
    changed = physical(project)
    assert call(client, 'assistant_confirm', plan_id=plan['plan_id'], digest=plan['digest'],
                approved=True)['kind'] == 'stale_plan'
    assert physical(project) == changed
    path.write_bytes(original)


def test_bind_native_port_to_inherited_root(mcp):
    client, project = mcp
    marker = _family(project)
    (project / 'assembly.tscn').write_bytes(ROOT)
    (project / 'coordinator.gd').write_bytes(b'extends Node3D\n@export var unit: Node3D\n@export var label: Label\n')
    attach = dict(op='attach_script', node='.', script='res://coordinator.gd')
    place = _place('Mounted', 'derived.tscn')
    before = physical(project)
    assert _refusal(client, project, place, attach, _bind('label', 'Mounted'))['details']['native_code'] == 'property_type'
    assert _refusal(client, project, place, attach, _bind('unit', 'Mounted/Interior'))['kind'] == 'denied'
    actions = place, attach, _bind('unit', 'Mounted')
    preview = _edit(client, *actions)
    assert physical(project) == before and not marker.exists()
    _stale(client, project, preview, 'base.tscn')
    plan = _edit(client, *actions)
    receipt = _apply(client, project, plan, before)
    saved = physical(project)
    repeat = _edit(client, HUD)
    for step in (plan, repeat):
        text = step['diffs'][0]['after']
        assert _links(text) == {'Mounted': (DERIVED, 'res://derived.tscn')}
        assert 'unit = NodePath("Mounted")' in text and 'base.tscn' not in text and 'Interior' not in text
    second = _apply(client, project, repeat, saved)
    _undo(client, project, repeat, second, saved)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()


@pytest.mark.parametrize('source,uid', [('base', BASE), ('derived', DERIVED)])
def test_neighbor_edit_preserves_scalar_overrides(mcp, source, uid):
    client, project = mcp
    marker = _family(project)
    (project / 'assembly.tscn').write_text(
        '[gd_scene format=3]\n'
        f'[ext_resource type="PackedScene" uid="{uid}" path="res://{source}.tscn" id="u"]\n'
        '[node name="Assembly" type="Node3D"]\n'
        '[node name="Mounted" parent="." unique_id=112900 instance=ExtResource("u")]\n'
        'speed = 7.5\nenabled = false\ncount = -2\n'
        '[node name="Spare" parent="." unique_id=112901 instance=ExtResource("u")]\n'
        'speed = 9.25\n', encoding='utf-8')
    before = physical(project)
    assert _refusal(client, project, dict(HUD, parent='Mounted'))['kind'] == 'denied'
    preview = _edit(client, HUD)
    assert physical(project) == before and not marker.exists()
    _stale(client, project, preview, 'unit.gd')
    plan = _edit(client, HUD)
    receipt = _apply(client, project, plan, before)
    saved = physical(project)
    repeat = _edit(client, dict(HUD, name='Status'))
    for step in (plan, repeat):
        text = step['diffs'][0]['after']
        assert _links(text) == {name: (uid, f'res://{source}.tscn') for name in ('Mounted', 'Spare')}
        assert 'unit.gd' not in text and 'Interior' not in text
        for name, unique, values in [('Mounted', 112900, {'speed = 7.5', 'enabled = false', 'count = -2'}),
                                     ('Spare', 112901, {'speed = 9.25'})]:
            node = re.search(rf'^\[node name="{name}" [^\n]*unique_id={unique} [^\n]*\]\n([^\[]*)', text, re.M)
            assert node and set(node[1].strip().splitlines()) == values
    second = _apply(client, project, repeat, saved)
    _undo(client, project, repeat, second, saved)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()


def test_add_sibling_in_inherited_scene(mcp):
    client, project = mcp
    marker = _family(project)
    (project / 'assembly.tscn').write_bytes((project / 'derived.tscn').read_bytes() + b'speed = 7.5\nenabled = false\n')
    before = physical(project)
    _refusal(client, project, dict(HUD, name='Interior'))
    _refusal(client, project, dict(HUD, parent='Interior'))
    plan = _edit(client, HUD)
    receipt = _apply(client, project, plan, before)
    saved = physical(project)
    repeat = _edit(client, dict(HUD, name='Status'))
    for step in (plan, repeat):
        text = step['diffs'][0]['after']
        assert _links(text) == {'Derived': (BASE, 'res://base.tscn')}
        assert 'speed = 7.5' in text and 'enabled = false' in text
        assert 'name="Overlay"' in text and 'Interior' not in text and 'unit.gd' not in text
    second = _apply(client, project, repeat, saved)
    _undo(client, project, repeat, second, saved)
    _undo(client, project, plan, receipt, before)
    assert not marker.exists()


@pytest.mark.parametrize('file,body,reason,extension', [
    ('catalog.tres', b'[gd_resource type="Resource" format=3]\n'
                     b'[ext_resource type="Script" path="res://private_script.gd" id="s"]\n'
                     b'[resource]\nscript = ExtResource("s")\n', 'scripted_resource', '.tres'),
    ('stone.gdshader', b'shader_type spatial;\n#include "private_include.gdshaderinc"\n',
     'loaded_shader_include', '.gdshaderinc'),
    ('base.tscn', b'[gd_scene format=3]\n'
                  b'[ext_resource type="RDShaderFile" path="res://private_compute.glsl" id="c"]\n'
                  b'[node name="Base" type="Node3D"]\n', 'unsupported_shader', '.glsl'),
])
def test_strict_preview_identifies_the_blocking_asset_without_echoing_source(mcp, file, body, reason, extension):
    client, project = mcp
    (project / file).write_bytes(body)
    (project / 'assembly.tscn').write_bytes(
        b'[gd_scene format=3]\n[ext_resource type="Resource" path="res://' + file.encode() +
        b'" id="1"]\n[node name="Assembly" type="Node3D"]\nmetadata/source = ExtResource("1")\n')
    refusal = _refusal(client, project, HUD)
    assert refusal['kind'] == 'denied' and 'plan_id' not in refusal
    assert refusal.get('details') == dict(isolation_reason=reason, source='res://' + file, line=2)
    assert extension in refusal['message'] and 'Godot' in refusal['hint']
    assert 'private_' not in str(refusal) and str(project) not in str(refusal)
    assert 'do not remove scripts or overrides to force a preview' in client.rpc('initialize')['instructions']
