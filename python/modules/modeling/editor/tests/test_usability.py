"""Semantic addresses and executable hinge guidance, not depth-safety acceptance."""
from copy import deepcopy
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.editor.domain import affine as a
from python.modules.modeling.editor.domain.query import world_matrices


@pytest.mark.parametrize('axis,sign,face', [
    (0,-1,'left/-X'), (0,1,'right/+X'), (1,-1,'bottom/-Y'),
    (1,1,'top/+Y'), (2,-1,'front/-Z'), (2,1,'back/+Z')])
@pytest.mark.parametrize('basis', [a.I, [-2,0,0, .5,3,0, .2,.4,4]])
def test_box_conflict_names_element_face_independent_of_world_frame(axis, sign, face, basis):
    core=ModelingCore()
    position=[0,0,0];position[axis]=sign*.75
    doc,_=core.apply(core.new('faces'),[
        dict(op='add',type='group',id='frame',basis=basis,position=[4,5,6]),
        dict(op='add',type='box',id='body',parent='frame',geometry=dict(size=[2,2,2])),
        dict(op='add',type='box',id='deco',parent='frame',position=position,
             geometry=dict(size=[.5,.5,.5]))], 'setup')
    before=deepcopy(doc)
    issue=core.diagnose(doc)['issues'][0]
    assert issue['face']==issue['other_face']==face
    assert issue['face_space']=='element' and issue['coordinate_space']=='world'
    world=world_matrices(doc)['body']
    local=a.vector(a.inverse(world[0]),a.sub(issue['point'],world[1]))
    assert local[axis]==pytest.approx(sign)
    assert doc==before and issue['repair_applied'] is False


@pytest.mark.parametrize('offset,radius,height,face', [
    (0,1,2,'side/0'), (-.75,.4,.5,'bottom/-Y'), (.75,.4,.5,'top/+Y')])
def test_cylinder_conflict_distinguishes_side_segment_and_caps(offset, radius, height, face):
    core=ModelingCore()
    doc,_=core.apply(core.new('caps'),[
        dict(op='add',type='cylinder',id='body',geometry=dict(radius=1,height=2,segments=5)),
        dict(op='add',type='cylinder',id='deco',position=[0,offset,0],
             geometry=dict(radius=radius,height=height,segments=5))], 'setup')
    issue=core.diagnose(doc)['issues'][0]
    assert issue['face']==issue['other_face']==face
    assert issue['coordinate_space']=='world' and issue['face_space']=='element'


def test_local_face_consent_does_not_disclose_unapproved_type_or_world_transform():
    core=ModelingCore()
    doc,_=core.apply(core.new('scope'),[
        dict(op='add',type='group',id='hidden',position=[20,0,0]),
        dict(op='add',type='box',id='body',parent='hidden'),
        dict(op='add',type='box',id='deco',parent='hidden')], 'setup')
    report=core.diagnose(doc)
    for fields in (['id'],['id','geometry'],['id','type']):
        issue=core.diagnostic_feedback(report,['body','deco'],fields,doc)['issues'][0]
        assert 'face' not in issue and 'face_space' not in issue
    issue=core.diagnostic_feedback(report,['body','deco'],['id','type','geometry'],doc)['issues'][0]
    assert issue['face']=='left/-X' and issue['face_space']=='element'
    assert 'point' not in issue and 'normal' not in issue and 'coordinate_space' not in issue
    assert issue['details_omitted']


def test_explicit_world_center_and_rotated_parent_hinge_have_distinct_verified_contracts():
    core=ModelingCore()
    doc,_=core.apply(core.new('hinge'),[
        dict(op='add',type='group',id='frame',basis=a.euler([0,30,0]),position=[3,0,2]),
        dict(op='add',type='box',id='lid',parent='frame',position=[0,.75,0],
             geometry=dict(size=[1.2,.1,.8])),
        dict(op='pivot',id='lid',value=[0,-.05,.4])], 'setup')
    row=doc['elements'][1]
    assert row['position']==pytest.approx([0,.7,.4])
    hinge=a.point(world_matrices(doc)['lid'],row['pivot'])
    opened,_=core.apply(doc,[dict(op='transform',ids=['lid'],kind='rotate',
        space='local',value=[75,0,0])], 'open')
    assert a.point(world_matrices(opened)['lid'],row['pivot'])==pytest.approx(hinge)
    closed,_=core.apply(opened,[dict(op='transform',ids=['lid'],kind='rotate',
        space='local',value=[-75,0,0])], 'close')
    assert closed['elements'][1]['basis']==pytest.approx(row['basis'],abs=1e-14)
    centered,_=core.apply(doc,[dict(op='transform',ids=['lid'],kind='rotate',
        space='world',value=[90,0,0],center=[0,0,0])], 'world-center')
    actual=a.point(world_matrices(centered)['lid'],row['pivot'])
    assert actual==pytest.approx([hinge[0],-hinge[2],hinge[1]])
    with pytest.raises(AppError,match='world space only'):
        core.apply(doc,[dict(op='transform',ids=['lid'],kind='rotate',
            space='local',value=[75,0,0],center=[0,0,0])], 'invalid-local-center')
