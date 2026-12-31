"""Verify UID/path disagreement against real Godot and the read-only MCP check."""
import json
import os
from pathlib import Path
import re
import subprocess

import pytest

from tests.py.live.test_scene_plan_plugins import Stdio
from tests.py.transfer_t1.test_write import physical


pytestmark = pytest.mark.needs_live

SCENES = {
    'parent_order.tscn': (
        '[gd_scene format=3]\n'
        '[node name="Root" type="Node"]\n'
        '[node name="Child" type="Node" parent="Parent"]\n'
        '[node name="Parent" type="Node" parent="."]\n'
    ),
    'missing_parent.tscn': (
        '[gd_scene format=3]\n'
        '[node name="Root" type="Node"]\n'
        '[node name="Child" type="Node" parent="Ghost"]\n'
    ),
    'missing_connection.tscn': (
        '[gd_scene format=3]\n'
        '[node name="Root" type="Node"]\n'
        '[connection signal="pressed" from="Ghost" to="Other" method="_on_pressed"]\n'
    ),
    'missing_nodepath.tscn': (
        '[gd_scene format=3]\n'
        '[node name="Root" type="Node"]\n'
        'target = NodePath("Ghost")\n'
    ),
}


def _scene(uid):
    return ('[gd_scene load_steps=2 format=3]\n'
            '[ext_resource type="Script" path="res://scripts/second.gd" '
            f'uid="{uid}" id="1"]\n'
            '[node name="Root" type="Node"]\n'
            'script = ExtResource("1")\n')


def _invalid_uid_scene():
    return ('[gd_scene uid="uid://dummy" load_steps=2 format=3]\n'
            '[ext_resource type="Script" path="res://scripts/second.gd" '
            'uid="uid://dummy2" id="1"]\n'
            '[node name="Root" type="Node"]\n'
            'script = ExtResource("1")\n')


@pytest.mark.parametrize('packaged', [False, True], ids=['source', 'installed-exe'])
def test_uid_path_disagreement_is_reported_without_editing_project(tmp_path, monkeypatch, packaged):
    godot = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    executable = Path(os.environ.get('GODOT_AGENT_TEST_SERVER_EXE', '')) if packaged else None
    if not godot.is_file() or (packaged and not executable.is_file()):
        pytest.skip('explicit Godot and installed EXE required; skip is not acceptance')

    project, profile = tmp_path / 'project', tmp_path / 'profile'
    scripts = project / 'scripts'
    scripts.mkdir(parents=True)
    profile.mkdir()
    for key in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'XDG_CONFIG_HOME',
                'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'DOTNET_CLI_HOME'):
        monkeypatch.setenv(key, str(profile))
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path / 'agent-config'))
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(godot))
    (project / 'project.godot').write_text(
        '[application]\nconfig/name="UID path verification"\n', encoding='utf-8')
    first = scripts / 'first.gd'
    second = scripts / 'second.gd'
    first.write_text('extends Node\nconst MARKER := "FIRST"\n', encoding='utf-8')
    second.write_text('extends Node\nconst MARKER := "SECOND"\n', encoding='utf-8')
    first_uid = 'uid://c08paxs72bwfj'
    Path(str(first) + '.uid').write_text(first_uid + '\n', encoding='utf-8')

    opened = subprocess.run(
        [str(godot), '--headless', '--editor', '--path', str(project), '--quit'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=90)
    assert opened.returncode == 0, opened.stdout
    second_uid = Path(str(second) + '.uid').read_text(encoding='utf-8').strip()
    assert re.fullmatch(r'uid://[a-z0-9]{10,}', second_uid) and second_uid != first_uid

    matching = project / 'matching.tscn'
    mismatch = project / 'mismatch.tscn'
    invalid_uid = project / 'invalid_uid.tscn'
    matching_text = _scene(second_uid)
    mismatch_text = _scene(first_uid)
    invalid_uid_text = _invalid_uid_scene()
    matching.write_text(matching_text, encoding='utf-8')
    mismatch.write_text(mismatch_text, encoding='utf-8')
    invalid_uid.write_text(invalid_uid_text, encoding='utf-8')
    for name, text in SCENES.items():
        (project / name).write_text(text, encoding='utf-8')

    before = physical(project)
    client = Stdio(project, tmp_path / 'state', tmp_path / 'mcp.log', executable)
    try:
        client.rpc('initialize', protocolVersion='2025-11-25', capabilities={},
                   clientInfo={'name': 'TSCN UID verification', 'version': '1'})
        answers = {}
        cases = [('matching.tscn', matching_text), ('mismatch.tscn', mismatch_text),
                 ('invalid_uid.tscn', invalid_uid_text)]
        cases.extend(SCENES.items())
        for name, content in cases:
            reply = client.rpc('tools/call', name='check', arguments={
                'path': 'res://' + name, 'content': content})
            payload = json.loads(reply['content'][0]['text'])
            assert reply['isError'] is False and payload['ok'], payload
            answers[name] = payload['result']
        assert answers['matching.tscn']['fixed'] == matching_text
        assert answers['matching.tscn']['changed'] is False
        assert answers['matching.tscn']['problems'] == []
        invalid = answers['invalid_uid.tscn']
        assert invalid['changed'] is True and invalid['problems'] == [], invalid
        assert 'uid="uid://dummy' not in invalid['fixed']
        ambiguous = answers['mismatch.tscn']
        assert ambiguous['fixed'] == mismatch_text and ambiguous['changed'] is False
        assert len(ambiguous['problems']) == 1
        problem = ambiguous['problems'][0]
        assert 'res://scripts/second.gd' in problem and first_uid in problem and second_uid in problem
        assert 'Файл не изменён' in problem

        ordered = answers['parent_order.tscn']
        assert ordered['changed'] is True and ordered['problems'] == [], ordered
        assert ordered['fixed'].index('name="Parent"') < ordered['fixed'].index('name="Child"')
        for name in ('missing_parent.tscn', 'missing_connection.tscn', 'missing_nodepath.tscn'):
            ambiguous = answers[name]
            assert ambiguous['fixed'] == SCENES[name] and ambiguous['changed'] is False, ambiguous
            assert ambiguous['problems'], ambiguous
        for name, candidate in (('parent_order.tscn', ordered['fixed']),
                                ('invalid_uid.tscn', invalid['fixed'])):
            reply = client.rpc('tools/call', name='check', arguments={
                'path': 'res://' + name, 'content': candidate})
            payload = json.loads(reply['content'][0]['text'])
            assert reply['isError'] is False and payload['ok'], payload
            checked = payload['result']
            assert checked['fixed'] == candidate and checked['changed'] is False, checked
            assert checked['problems'] == [], checked
        assert physical(project) == before
    finally:
        client.close()

    fixed_order = project / 'parent_order.fixed.tscn'
    fixed_order.write_text(ordered['fixed'], encoding='utf-8')
    fixed_uid = project / 'invalid_uid.fixed.tscn'
    fixed_uid.write_text(invalid['fixed'], encoding='utf-8')
    probe = project / 'uid_probe.gd'
    probe.write_text('''extends SceneTree
func _initialize() -> void:
    for key in ["matching", "mismatch", "invalid_uid"]:
        var resource_key: String = "invalid_uid.fixed" if key == "invalid_uid" else key
        var path: String = "res://" + resource_key + ".tscn"
        var resource: Resource = ResourceLoader.load(path)
        assert(resource is PackedScene)
        var scene: Node = (resource as PackedScene).instantiate()
        var script: Script = scene.get_script() as Script
        assert(script != null)
        print("UID_SCENE_RESULT|" + key + "|" + str(script.get("MARKER")))
        scene.free()
    var ordered_resource: Resource = ResourceLoader.load("res://parent_order.fixed.tscn")
    assert(ordered_resource is PackedScene)
    var ordered_scene: Node = (ordered_resource as PackedScene).instantiate()
    assert(ordered_scene.get_node_or_null("Parent/Child") != null)
    print("ORDERED_SCENE_RESULT|true")
    ordered_scene.free()
    for key in ["missing_parent", "missing_connection", "missing_nodepath"]:
        var missing: Resource = ResourceLoader.load("res://" + key + ".tscn")
        print("AMBIGUOUS_SCENE_RESULT|" + key + "|" + str(missing is PackedScene))
    quit()
''', encoding='utf-8')

    opened = subprocess.run(
        [str(godot), '--headless', '--editor', '--path', str(project), '--quit'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=90)
    assert opened.returncode == 0, opened.stdout
    compiled = subprocess.run(
        [str(godot), '--headless', '--path', str(project), '--script', 'res://uid_probe.gd'],
        env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='replace', timeout=60)
    assert compiled.returncode == 0, compiled.stdout
    results = dict(re.findall(r'^UID_SCENE_RESULT\|(matching|mismatch|invalid_uid)\|(FIRST|SECOND)$',
                              compiled.stdout, re.M))
    assert results == {'matching': 'SECOND', 'mismatch': 'FIRST', 'invalid_uid': 'SECOND'}, compiled.stdout
    assert 'ORDERED_SCENE_RESULT|true' in compiled.stdout, compiled.stdout
    ambiguous = dict(re.findall(r'^AMBIGUOUS_SCENE_RESULT\|(missing_parent|missing_connection|missing_nodepath)\|(true|false)$',
                                compiled.stdout, re.M))
    assert ambiguous == {'missing_parent': 'true', 'missing_connection': 'true',
                         'missing_nodepath': 'true'}, compiled.stdout
