"""Real native serialization and clean-engine instantiation, no project scripts."""
import os
from pathlib import Path
import shutil
import subprocess
import pytest
from python.modules.modeling.editor.app import ModelingCore
from python.substrate.engine.modeling_scene import ModelingScene

ROOT = Path(__file__).resolve().parents[3]


def test_export_deterministic_scene_load_pivot_materials_and_local_meshes(tmp_path):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires explicit real Godot; skip is not acceptance')
    core = ModelingCore()
    document, _ = core.apply(core.new('chest', 'Untrusted [node script="res://evil.gd"]'), [
        dict(op='material_add',material=dict(id='blue',name='Blue',color=[.2,.4,.6,1],metallic=.25,roughness=.75)),
        dict(op='add',id='g',type='group',name='Group unique_id=123',position=[3,0,0],basis=[0,0,-2,0,1,0,3,0,0]),
        dict(op='add',id='body',type='box',parent='g',position=[0,.4,0],geometry=dict(size=[1.2,.6,.8])),
        dict(op='add',id='lid',type='box',parent='g',material='blue',position=[0,.75,0],geometry=dict(size=[1.2,.1,.8])),
        dict(op='pivot',id='lid',value=[0,-.05,.4]),
        dict(op='add',id='peg',type='cylinder',parent='g',geometry=dict(radius=.1,height=.2,segments=5)),
    ], 'setup')
    serializer = ModelingScene()
    before = core.serialize(document)
    scene = serializer.serialize(core.export_spec(document))
    assert scene == serializer.serialize(core.export_spec(document))
    assert before == core.serialize(document)
    assert b'ext_resource' not in scene and b' unique_id=123__g' in scene
    project = tmp_path/'clean-project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n','utf-8')
    (project/'model.tscn').write_bytes(scene)
    shutil.copyfile(ROOT/'tests/godot/modeling/export_roundtrip.gd',project/'verify.gd')
    result = subprocess.run([godot,'--headless','--path',str(project),'--script','verify.gd','--quit-after','120'],
                            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
    (tmp_path/'godot-export.log').write_text(result.stdout+'\n'+result.stderr,'utf-8')
    assert result.returncode == 0 and 'MODELING_EXPORT_OK' in result.stdout, result.stdout+result.stderr
    assert (project/'model.tscn').read_bytes() == scene
