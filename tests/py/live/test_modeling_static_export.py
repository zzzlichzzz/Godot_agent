"""Real isolated serializer/render comparisons; never modifies a user's model."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import pytest
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.compiler.api import ModelCompiler
from python.substrate.engine.modeling_scene import ModelingScene

ROOT = Path(__file__).resolve().parents[3]


def fixture(body_group='body'):
    core = ModelingCore()
    document, _ = core.apply(core.new('merged_fixture'), [
        dict(op='material_add',material=dict(id='metal',name='Metal',color=[.25,.35,.5,1],metallic=.6,roughness=.4)),
        dict(op='material_add',material=dict(id='glass',name='Glass',color=[.3,.7,1,.3],metallic=0,roughness=.5)),
        dict(op='add',id='root',type='group',basis=[.8660254,0,-.5,0,1,0,.5,0,.8660254]),
        dict(op='add',id=body_group,type='group',parent='root'),
        dict(op='add',id='front',type='box',parent=body_group,position=[0,.4,-.4],geometry=dict(size=[1.2,.6,.08])),
        dict(op='add',id='back',type='box',parent=body_group,position=[0,.4,.4],geometry=dict(size=[1.2,.6,.08])),
        dict(op='add',id='ornament',type='cylinder',parent=body_group,material='metal',position=[0,.4,-.5],geometry=dict(radius=.08,height=.3,segments=12)),
        dict(op='add',id='hidden',type='box',parent=body_group,visible=False),
        dict(op='add',id='glass',type='box',parent=body_group,material='glass',position=[.5,.4,0],geometry=dict(size=[.04,.4,.5])),
        dict(op='add',id='lid',type='group',parent='root',position=[0,.78,0]),
        dict(op='add',id='panel',type='box',parent='lid',geometry=dict(size=[1.2,.08,.9])),
        dict(op='add',id='band',type='box',parent='lid',material='metal',position=[.3,.065,0],geometry=dict(size=[.08,.04,.9])),
        dict(op='pivot',id='lid',value=[0,-.04,.45]),
    ], 'fixture')
    return core,document


@pytest.mark.needs_live
@pytest.mark.parametrize('body_group',['body','world'])
def test_static_compilation_preserves_world_attributes_pixels_and_hinge(tmp_path,body_group):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot: pytest.skip('requires explicitly selected real Godot')
    assert Path(godot).is_file()
    core,document = fixture(body_group)
    source = core.serialize(document)
    project = tmp_path/'project'; project.mkdir()
    (project/'source.gamodel.json').write_bytes(source)
    scenes = {}
    for mode, groups in [('ordinary',[]),('merged',[body_group,'lid'])]:
        spec=ModelCompiler().compile(core,document,groups)
        scene=ModelingScene().serialize(spec)
        scenes[mode]=scene
        (project/(mode+'.tscn')).write_bytes(scene)
        assert scene==ModelingScene().serialize(spec)
    (project/'project.godot').write_text('config_version=5\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n','utf-8')
    (project/'probe.gd').write_bytes((ROOT/'tests/godot/modeling/static_export.gd').read_bytes())
    env=dict(os.environ,APPDATA=str(tmp_path/'roaming'),LOCALAPPDATA=str(tmp_path/'local'))
    for index,args in enumerate((['--headless','--editor','--path',str(project),'--import'],
        ['--path',str(project),'--rendering-method','gl_compatibility','--resolution','640x480','--script','probe.gd','--quit-after','600'])):
        run=subprocess.run([godot,*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120,env=env)
        output=run.stdout+'\n'+run.stderr
        (tmp_path/f'godot-{index}.log').write_text(output,'utf-8')
        assert run.returncode==0 and 'SCRIPT ERROR' not in output and 'Parse Error' not in output,output
    assert 'STATIC_EXPORT_RENDER_OK' in output,output
    comparison=json.loads((project/'comparison.json').read_text('utf-8'))
    assert comparison['source_meshes']==7 and comparison['output_meshes']==4
    assert comparison['angles']==[0,45,75]
    assert core.serialize(document)==source==(project/'source.gamodel.json').read_bytes()
    for name,raw in scenes.items():
        assert (project/(name+'.tscn')).read_bytes()==raw
        assert (project/(name+'-75.png')).stat().st_size>2000
    (tmp_path/'manifest.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(source).hexdigest(),
        comparison=comparison,scene_sha256={key:hashlib.sha256(raw).hexdigest() for key,raw in scenes.items()}),indent=2),'utf-8')
