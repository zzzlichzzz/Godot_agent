"""Real Godot script/scene UI checks; not manual/provider acceptance M01–M17."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
from tests.py.live.editor_probe import enable_probe

ROOT=Path(__file__).resolve().parents[3]
PROBE='''@tool
extends EditorPlugin
class McpRequestCapture extends Node:
    var request: Dictionary = {}
    func command(action: String, extra: Dictionary = {}) -> Dictionary:
        request = extra.duplicate(true)
        request["action"] = action
        return {"ok":false,"kind":"denied","message":"Request captured by isolated UI regression."}
var root: Window:
    get: return get_tree().root
var process_frame: Signal:
    get: return get_tree().process_frame
func quit(code=0): get_tree().quit(code)
func _enter_tree():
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
    var native_client: Node = screen.client
    var capture := McpRequestCapture.new()
    screen.add_child(capture)
    screen.client = capture
    await screen.mcp.prepare("isolated_request_capture")
    screen.client = native_client
    var request_file := FileAccess.open("res://mcp_request.json",FileAccess.WRITE)
    request_file.store_string(JSON.stringify(capture.request))
    request_file.close()
    assert(capture.request.continue_previous==false)
    if "animations" not in capture.request.fields:
        print("MODELING_NATIVE_MCP_ANIMATIONS_MISSING")
        quit(12)
        return
    screen.client = capture
    await screen.mcp.prepare("isolated_request_capture",true)
    screen.client = native_client
    assert(capture.request.continue_previous==true)
    var continued_file := FileAccess.open("res://mcp_continuation_request.json",FileAccess.WRITE)
    continued_file.store_string(JSON.stringify(capture.request))
    continued_file.close()
    capture.queue_free()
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
    assert(screen.viewport.component_selected.is_connected(screen._viewport_component_selection))
    assert(screen.inspector.topology_requested.is_connected(screen._topology_requested))
    screen.inspector.display(data.mesh_element,{"default":data.material})
    screen.inspector.show_topology("vertices",data.topology.vertices,3,0)
    var operations=[]
    screen.inspector.operations_requested.connect(func(value): operations.append(value))
    var vertex_buttons: Array[Button] = []
    for button in screen.inspector.find_children("*","Button",true,false):
        if button.text == "Применить вершину": vertex_buttons.append(button)
    assert(vertex_buttons.size()==data.topology.vertices.size())
    for index in vertex_buttons.size():
        vertex_buttons[index].pressed.emit()
        var operation=operations.back()[0]
        assert(operation.op=="mesh_vertex_set" and operation.id=="mesh")
        assert(operation.vertex_id==data.topology.vertices[index].id)
    screen.inspector._topology_component="faces"
    screen.inspector.show_topology("faces",data.topology.faces,1,0,"f0")
    assert("f0" in screen.inspector._topology_status.text)
    screen.inspector._topology_component="corners"
    screen.inspector.show_topology("corners",data.topology.corners,3,0)
    var corner_buttons: Array[Button] = []
    for button in screen.inspector.find_children("*","Button",true,false):
        if button.text == "Применить UV": corner_buttons.append(button)
    assert(corner_buttons.size()==data.topology.corners.size())
    for index in corner_buttons.size():
        corner_buttons[index].pressed.emit()
        var operation=operations.back()[0]
        assert(operation.op=="mesh_corner_uv_set" and operation.id=="mesh")
        assert(operation.corner_id==data.topology.corners[index].id)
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
    mesh_core=ModelingCore()
    mesh_doc,_=mesh_core.apply(mesh_core.new('mesh-ui'),[
        dict(op='upgrade_schema',version=5),dict(op='add',id='mesh',type='mesh',geometry={
            'vertices':[dict(id='v0',position=[0,0,0]),dict(id='v1',position=[1,0,0]),dict(id='v2',position=[0,0,1])],
            'faces':[dict(id='f0',material='default',uv_island='island',corners=[
                dict(id='c0',vertex='v0',uv=[0,0]),dict(id='c1',vertex='v1',uv=[1,0]),dict(id='c2',vertex='v2',uv=[0,1])])],
            'uv_islands':[dict(id='island',faces=['f0'])]})],'mesh-create')
    topology={component:mesh_core.read(mesh_doc,view='topology',ids=['mesh'],component=component)['items']
              for component in ('vertices','faces','corners')}
    project=tmp_path/'project'
    destination=project/'addons'/'godot_agent'
    destination.mkdir(parents=True)
    shutil.copytree(ROOT/'editor',destination/'editor',ignore=shutil.ignore_patterns('*.uid','__pycache__'))
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Modeling isolated UI test"\n',encoding='utf-8')
    (project/'probe.gd').write_text(PROBE,encoding='utf-8')
    shutil.copyfile(ROOT/'tests/godot/modeling/context_consent.gd',project/'context_consent.gd')
    (project/'mesh.json').write_text(json.dumps(dict(items=core.meshes(doc,['body'])['meshes'],
        element=doc['elements'][0],material=doc['materials'][0],mesh_element=mesh_doc['elements'][0],
        topology=topology)),encoding='utf-8')
    env=dict(os.environ,APPDATA=str(tmp_path/'profile'),LOCALAPPDATA=str(tmp_path/'local-profile'))
    imported=subprocess.run([godot,'--headless','--editor','--path',str(project),'--import'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=120)
    assert imported.returncode==0,imported.stdout+imported.stderr
    enable_probe(project)
    probe=subprocess.run([godot,'--headless','--editor','--path',str(project),'--quit-after','900'],
        capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,timeout=60)
    output=probe.stdout+probe.stderr
    (tmp_path/'godot.log').write_text(output,encoding='utf-8')
    assert probe.returncode==0 and 'MODELING_NATIVE_UI_OK' in output,output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output,output
    assert 'ERROR:' not in output,output
    request=json.loads((project/'mcp_request.json').read_text('utf-8'))
    assert request['action']=='mcp_prepare' and request['ids']==[]
    assert 'animations' in request['fields']
    assert request['continue_previous'] is False
    continued=json.loads((project/'mcp_continuation_request.json').read_text('utf-8'))
    assert continued==dict(request,continue_previous=True)
    for source in (doc,mesh_core.apply(mesh_doc,[dict(op='upgrade_schema',version=6)],'clips')[0]):
        context=core.context(source,request['ids'],request['fields'])
        assert context['animations']==[] and 'animations' in context['fields']
