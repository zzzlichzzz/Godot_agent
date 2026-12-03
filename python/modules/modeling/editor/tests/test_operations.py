"""Numeric oracles include full affine shear, not just axis-aligned cubes."""
import copy
import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.domain import affine as a
from python.modules.modeling.editor.domain.document import new_document
from python.modules.modeling.editor.serialization import canonical
from python.modules.modeling.editor.domain.operations import apply_batch
from python.modules.modeling.editor.domain.query import bounds, world_matrices


def edit(doc, ops, request='r'):
    return apply_batch(doc, ops, request)


def setup():
    return edit(new_document('m'), [
        {'op':'add', 'id':'g', 'type':'group', 'position':[10, 0, 0],
         'basis':[0, 2, 0, -3, 0, 0, 0, 0, 4]},
        {'op':'add', 'id':'b', 'type':'box', 'parent':'g', 'position':[1, 2, 3],
         'geometry':{'size':[2, 2, 2]}},
        {'op':'add', 'id':'h', 'type':'group', 'basis':a.euler([0, 0, 45])},
    ])[0]


def test_nested_nonuniform_rotated_parent_numeric_bounds():
    doc = setup()
    # Parent maps (x,y,z) -> (10-3y, 2x, 4z); child's center = (4,2,12).
    assert bounds(doc, ['b']) == {'min':[1, 0, 8], 'max':[7, 4, 16],
                                   'size':[6, 4, 8], 'center':[4, 2, 12]}


def test_reparent_preserves_exact_shear_world_and_group_ungroup():
    doc = setup()
    original = world_matrices(doc)['b']
    doc, _ = edit(doc, [{'op':'reparent', 'ids':['b'], 'parent':'h'}], 'reparent')
    actual = world_matrices(doc)['b']
    assert actual[0] == pytest.approx(original[0], abs=1e-12)
    assert actual[1] == pytest.approx(original[1], abs=1e-12)
    doc, _ = edit(doc, [{'op':'group', 'ids':['b'], 'id':'new', 'parent':'g'}], 'group')
    assert world_matrices(doc)['b'][0] == pytest.approx(original[0], abs=1e-12)
    doc, _ = edit(doc, [{'op':'ungroup', 'ids':['new']}], 'ungroup')
    assert world_matrices(doc)['b'][0] == pytest.approx(original[0], abs=1e-12)
    assert bounds(doc, ['b'])['center'] == pytest.approx([4, 2, 12])


def test_attach_to_rotated_group_boundary_in_group_space():
    doc = setup()
    doc, _ = edit(doc, [{'op':'add', 'type':'box', 'id':'extra'},
        {'op':'align', 'ids':['extra'], 'target':'b', 'space':'g', 'axis':'x',
         'source_side':'min', 'target_side':'max', 'offset':.25, 'orientation':'preserve'}], 'align')
    # In g-space b's max X=2; extra min X after alignment is 2.25.
    assert bounds(doc, ['extra'], space='g')['min'][0] == pytest.approx(2.25)


def test_mirror_nested_odd_cylinder_preserves_every_reflected_vertex_bounds():
    doc = setup()
    doc, _ = edit(doc, [{'op':'add', 'id':'c', 'parent':'g', 'type':'cylinder',
                         'position':[0, 1, 0], 'geometry':{'radius':1, 'height':2, 'segments':5}}], 'cylinder')
    original = bounds(doc, ['g'])
    doc, receipt = edit(doc, [{'op':'mirror', 'ids':['g'], 'axis':'x', 'plane':2,
                              'space':'world', 'copy':True}], 'mirror')
    clone = receipt['id_mappings']['g'][0]
    reflected = bounds(doc, [clone])
    assert reflected['min'] == pytest.approx([4-original['max'][0], *original['min'][1:]])
    assert reflected['max'] == pytest.approx([4-original['min'][0], *original['max'][1:]])
    assert a.determinant(world_matrices(doc)[clone][0]) > 0
    assert len({e['id'] for e in doc['elements']}) == len(doc['elements'])


def test_repeat_uses_frame_axes_and_returns_fresh_stable_subtree_ids():
    doc = setup()
    first, receipt = edit(doc, [{'op':'repeat', 'ids':['b'], 'count':2,
                                 'step':[1, 0, 0], 'space':'g'}], 'repeat')
    second, again = edit(doc, [{'op':'repeat', 'ids':['b'], 'count':2,
                               'step':[1, 0, 0], 'space':'g'}], 'repeat')
    assert canonical(first) == canonical(second) and receipt == again
    for n, clone in enumerate(receipt['id_mappings']['b'], 1):
        assert bounds(first, [clone])['center'] == pytest.approx([4, 2+2*n, 12])


def test_atomic_failure_does_not_return_or_mutate_partial_state():
    doc = setup()
    before = canonical(doc)
    with pytest.raises(AppError):
        edit(doc, [{'op':'set', 'id':'b', 'changes':{'name':'changed'}},
                   {'op':'reparent', 'ids':['g'], 'parent':'b'}], 'bad')
    assert canonical(doc) == before


def test_locked_descendant_prevents_group_delete_and_mirror():
    doc = setup()
    doc, _ = edit(doc, [{'op':'set', 'id':'b', 'changes':{'locked':True}}], 'lock')
    for op in ({'op':'delete', 'ids':['g']},
               {'op':'mirror', 'ids':['g'], 'axis':'x', 'plane':0, 'space':'world', 'copy':False}):
        with pytest.raises(AppError) as error: edit(doc, [op])
        assert error.value.kind == 'denied'
    doc, _ = edit(doc, [{'op':'set', 'id':'b', 'changes':{'locked':False}}], 'unlock')
    assert not next(e for e in doc['elements'] if e['id']=='b')['locked']


@pytest.mark.parametrize('op', [
    {'op':'exec', 'code':'print(1)'},
    {'op':'repeat', 'ids':['b'], 'count':1000, 'step':[1, 0, 0], 'space':'world'},
    {'op':'add', 'type':'cylinder', 'geometry':{'radius':1,'height':1,'segments':129}},
    {'op':'set', 'id':'b', 'changes':{'parent':'missing'}},
    {'op':'reparent', 'ids':['g'], 'parent':'g'},
    {'op':'add', 'type':'box', 'id':'b'},
    {'op':'align', 'ids':['g'], 'target':'b', 'space':'world', 'axis':'x',
     'source_side':'min', 'target_side':'max', 'offset':0, 'orientation':'preserve'},
])
def test_negative_operations_are_precommit(op):
    doc = setup()
    before = copy.deepcopy(doc)
    with pytest.raises(AppError): edit(doc, [op])
    assert doc == before
