"""Real shipped runtime viewer, including nested animation and static/no-clip models."""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.workspace.preview import output as preview_output
from python.substrate.engine.modeling_scene import ModelingScene

ROOT=Path(__file__).resolve().parents[3]


def fixture(animated):
    core=ModelingCore()
    ops=[dict(op='add',type='group',id='controls',position=[.3,.5,.2]),
         dict(op='add',type='box',id='body',geometry=dict(size=[1,.6,.6])),
         dict(op='add',type='box',id='button',parent='controls',position=[-.2,0,0],
              geometry=dict(size=[.15,.08,.15])),
         dict(op='add',type='cylinder',id='stick',parent='controls',position=[.2,0,0],
              geometry=dict(radius=.03,height=.25,segments=10))]
    if animated:
        ops.insert(0,dict(op='upgrade_schema',version=6))
        for id_,kind,translation,rotation in [
            ('button','button_press',[0,-.06,0],[0,0,0,1]),
            ('stick','joystick_tilt',[0,0,0],[0,0,math.sin(.15),math.cos(.15)])]:
            ops.append(dict(op='animation_clip_set',clip=dict(
                id=id_+'_motion',name=id_+' motion',kind=kind,duration_seconds=.2,loop=False,
                tracks=[dict(element_id=id_,keys=[
                    dict(time=0,translation_delta=[0,0,0],rotation_delta=[0,0,0,1]),
                    dict(time=.1,translation_delta=translation,rotation_delta=rotation),
                    dict(time=.2,translation_delta=[0,0,0],rotation_delta=[0,0,0,1])])])))
    doc,_=core.apply(core.new('preview_fixture','Viewer "quote" \\ [node type="Node"]'),ops,'fixture')
    return core,doc


@pytest.mark.needs_live
@pytest.mark.parametrize('animated',[False,True])
def test_fixed_saved_model_viewer_camera_clip_controls_and_pose_reset(tmp_path,monkeypatch,animated):
    godot=os.environ.get('GODOT_AGENT_GODOT_BIN','')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires explicit real Godot/renderer; skip is not acceptance')
    for key,name in [('TEMP','scratch'),('TMP','scratch'),('APPDATA','roaming'),('LOCALAPPDATA','local')]:
        (tmp_path/name).mkdir(exist_ok=True)
        monkeypatch.setenv(key,str(tmp_path/name))
    core,document=fixture(animated)
    before=core.serialize(document)
    scene=ModelingScene().serialize(core.export_spec(document))
    path,wrapper=preview_output(document,'res://models/model.tscn')
    assert wrapper==preview_output(document,'res://models/model.tscn')[1]
    assert b'script =' not in scene and core.serialize(document)==before
    project=tmp_path/'project';project.mkdir()
    (project/'project.godot').write_text('config_version=5\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n','utf-8')
    config=(project/'project.godot').read_bytes()
    (project/'models').mkdir();(project/'models/model.tscn').write_bytes(scene)
    viewer=project/path[6:];viewer.parent.mkdir(parents=True);viewer.write_bytes(wrapper)
    runtime=project/'addons/godot_agent/editor/runtime';runtime.mkdir(parents=True)
    shutil.copyfile(ROOT/'editor/runtime/model_preview.gd',runtime/'model_preview.gd')
    shutil.copyfile(ROOT/'tests/godot/modeling/model_preview.gd',project/'verify.gd')
    (project/'fixture.json').write_text(json.dumps(dict(path=path,animated=animated)),'utf-8')
    commands=[('import',['--headless','--editor','--import']),
              ('headless',['--headless','--script','verify.gd','--quit-after','900']),
              ('render',['--rendering-method','gl_compatibility','--script','verify.gd','--quit-after','1800'])]
    for name,args in commands:
        run=subprocess.run([godot,'--path',str(project),*args],cwd=project,capture_output=True,
            text=True,encoding='utf-8',errors='replace',timeout=90)
        text=run.stdout+'\n'+run.stderr;(tmp_path/f'preview-{name}.log').write_text(text,'utf-8')
        assert run.returncode==0 and not any(x in text for x in ('SCRIPT ERROR','ERROR:','Parse Error')),text
        if name!='import': assert 'MODEL_PREVIEW_RUNTIME_OK' in text,text
    assert (project/'preview-tested.png').stat().st_size>1000
    report=json.loads((project/'preview-result.json').read_text('utf-8'))
    assert report['clips']==(2 if animated else 0) and report['samples']==(2 if animated else 0)
    assert report['pose_reset'] and report['camera_controls'] and report['rendered_model_pixels']>100
    assert (project/'models/model.tscn').read_bytes()==scene and viewer.read_bytes()==wrapper
    assert (project/'project.godot').read_bytes()==config and core.serialize(document)==before
