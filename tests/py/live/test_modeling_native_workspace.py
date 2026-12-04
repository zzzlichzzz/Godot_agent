"""Real Godot script/scene UI checks; not manual/provider acceptance M01–M17."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[3]
PROBE='''extends SceneTree
func _initialize():
    call_deferred("check_workspace")
func check_workspace():
    var script=load("res://addons/godot_agent/editor/native/modeling/workspace.gd")
    if script==null or not script.can_instantiate():
        quit(11)
        return
    var screen=script.new()
    root.add_child(screen)
    await process_frame
    assert(screen.tree is Tree)
    assert(screen.viewport.view.own_world_3d)
    assert(screen.viewport.camera.current)
    assert(screen.viewport.gizmo != null)
    assert(is_instance_valid(screen.ai.client))
    await load("res://context_consent.gd").check(screen)
    assert(load("res://addons/godot_agent/editor/native/modeling/proposal.gd").can_instantiate())
    var data=JSON.parse_string(FileAccess.get_file_as_string("res://mesh.json"))
    screen.viewport.add_meshes(data.items,{"default":{"color":[.5,.3,.1,1]}},{})
    assert(screen.viewport.parts.get_child_count()==1)
    for projection in ["Спереди","Сбоку","Сверху","Изометрия","Перспектива"]:
        screen.viewport.projection(projection)
        assert(screen.viewport.camera.transform.is_finite())
    screen.inspector.display(data.element,{"default":data.material})
    # Collapsible cards replace the flat list, but all box editors remain native.
    assert(screen.inspector.find_children("*","SpinBox",true,false).size()==17)
    assert(screen.inspector.find_children("*","ColorPickerButton",true,false).size()==1)
    screen.queue_free()
    await process_frame
    print("MODELING_NATIVE_UI_OK")
    quit(0)
'''


def test_native_workspace_scripts_and_isolated_scene(tmp_path):
    godot=os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot or not Path(godot).is_file():
        pytest.skip('real Godot binary required; this skip is not native acceptance')
    from python.modules.modeling.editor.app import ModelingCore
    core=ModelingCore()
    doc,_=core.apply(core.new('m'),[dict(op='add',type='box',id='body',name='Корпус')],'create')
    project=tmp_path/'project'
    destination=project/'addons'/'godot_agent'
    destination.mkdir(parents=True)
    shutil.copytree(ROOT/'editor',destination/'editor',ignore=shutil.ignore_patterns('*.uid','__pycache__'))
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Modeling isolated UI test"\n',encoding='utf-8')
    (project/'probe.gd').write_text(PROBE,encoding='utf-8')
    shutil.copyfile(ROOT/'tests/godot/modeling/context_consent.gd',project/'context_consent.gd')
    (project/'mesh.json').write_text(json.dumps(dict(items=core.meshes(doc,['body'])['meshes'],
        element=doc['elements'][0],material=doc['materials'][0])),encoding='utf-8')
    env=dict(os.environ,APPDATA=str(tmp_path/'profile'),LOCALAPPDATA=str(tmp_path/'local-profile'))
    imported=subprocess.run([godot,'--headless','--editor','--path',str(project),'--import'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=120)
    assert imported.returncode==0,imported.stdout+imported.stderr
    probe=subprocess.run([godot,'--headless','--editor','--path',str(project),'--quit-after','120','--script','probe.gd'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=60)
    output=probe.stdout+probe.stderr
    assert probe.returncode==0 and 'MODELING_NATIVE_UI_OK' in output,output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output,output
