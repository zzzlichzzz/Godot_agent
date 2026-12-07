"""No public authority or game effects from the internal modeling data core."""
from copy import deepcopy
import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore


@pytest.mark.parametrize('changes', [dict(position=[1,0,0]), dict(basis=[2,0,0,0,1,0,0,0,1])])
def test_set_parent_transform_cannot_bypass_locked_descendant(changes):
    core = ModelingCore()
    document, _ = core.apply(core.new('m'), [dict(op='add',id='g',type='group'),
        dict(op='add',id='b',type='box',parent='g',locked=True)], 'initial')
    before = deepcopy(document)
    with pytest.raises(AppError) as error:
        core.apply(document, [dict(op='set',id='g',changes=changes)], 'bypass')
    assert error.value.kind == 'denied'
    assert document == before


@pytest.mark.parametrize('field', ['script','url','class','path','confirmed','allow_all'])
def test_untrusted_model_fields_never_become_code_paths_or_consent(field):
    core = ModelingCore()
    document = core.new('m')
    operation = dict(op='add',type='box',id='b')
    operation[field] = 'untrusted data'
    with pytest.raises(AppError):
        core.apply(document, [operation], 'injection')
    assert document['elements'] == []


@pytest.mark.parametrize('id', ['../foreign','res://x','C:\\x','https://invalid.example','a/b'])
def test_ids_cannot_be_interpreted_as_paths(id):
    core = ModelingCore()
    with pytest.raises(AppError) as error:
        core.apply(core.new('m'), [dict(op='add',type='box',id=id)], 'paths')
    assert error.value.kind == 'invalid_input'


@pytest.mark.parametrize('operation', ['mesh_extrude','mesh_inset','mesh_bevel','mesh_bridge','mesh_split'])
def test_topology_writes_honor_locked_ancestors_and_never_accept_consent_fields(operation):
    core = ModelingCore()
    geometry = dict(vertices=[
        dict(id='v0',position=[0,0,0]),dict(id='v1',position=[1,0,0]),
        dict(id='v2',position=[1,0,1]),dict(id='v3',position=[0,0,1])],
        faces=[dict(id='face',material='default',uv_island='island',corners=[
            dict(id='c0',vertex='v0',uv=[0,0]),dict(id='c1',vertex='v1',uv=[1,0]),
            dict(id='c2',vertex='v2',uv=[1,1]),dict(id='c3',vertex='v3',uv=[0,1])])],
        uv_islands=[dict(id='island',faces=['face'])])
    document, _ = core.apply(core.new('locked-topology'), [dict(op='upgrade_schema',version=5),
        dict(op='add',id='assembly',type='group'),
        dict(op='add',id='panel',type='mesh',parent='assembly',geometry=geometry),
        dict(op='set',id='assembly',changes={'locked':True})], 'locked-source')
    before = deepcopy(document)
    edit = dict(op=operation,id='panel')
    if operation in ('mesh_extrude', 'mesh_inset'):
        edit.update(face_id='face', distance=.1)
    elif operation == 'mesh_bevel':
        edit.update(face_id='face', distance=.1, depth=.02)
    elif operation == 'mesh_bridge':
        edit.update(face_a='face', face_b='other')
    else:
        edit.update(face_id='face', corner_a='c0', corner_b='c2')
    with pytest.raises(AppError) as error:
        core.apply(document,[edit],'locked-edit')
    assert error.value.kind == 'denied'
    assert document == before

    untrusted = dict(edit, confirmed=True)
    with pytest.raises(AppError) as error:
        core.apply(document,[untrusted],'untrusted-consent')
    assert error.value.kind == 'invalid_input'
    assert document == before


@pytest.mark.parametrize('operation', ['animation_clip_set', 'animation_clip_remove'])
def test_animation_writes_honor_locked_ancestors_and_never_accept_consent(operation):
    core = ModelingCore()
    clip = {'id':'press','name':'Press','kind':'button_press','duration_seconds':.1,'loop':False,
        'tracks':[{'element_id':'button','keys':[
            {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
            {'time':.1,'translation_delta':[0,-.01,0],'rotation_delta':[0,0,0,1]}]}]}
    ops = [{'op':'upgrade_schema','version':6}, {'op':'add','id':'controls','type':'group'},
           {'op':'add','id':'button','type':'box','parent':'controls'}]
    if operation == 'animation_clip_remove':
        ops.append({'op':'animation_clip_set','clip':clip})
    ops.append({'op':'set','id':'controls','changes':{'locked':True}})
    document, _ = core.apply(core.new('locked-animation'), ops, 'locked-source')
    before = deepcopy(document)
    edit = ({'op':operation,'clip':clip} if operation == 'animation_clip_set'
            else {'op':operation,'id':'press'})
    with pytest.raises(AppError) as error:
        core.apply(document,[edit],'locked-animation-edit')
    assert error.value.kind == 'denied' and document == before
    with pytest.raises(AppError) as error:
        core.apply(document,[dict(edit,confirmed=True)],'animation-consent-injection')
    assert error.value.kind == 'invalid_input' and document == before
