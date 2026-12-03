"""Independent context and selection-edit boundaries, without IO or a provider."""
from copy import deepcopy
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore


def source():
    core = ModelingCore()
    doc, _ = core.apply(core.new('model'), [
        dict(op='add', id='group', type='group'),
        dict(op='add', id='lid', type='box', parent='group', name='Lid'),
        dict(op='add', id='body', type='box', name='PRIVATE BODY')], 'seed')
    return core, doc


def test_context_expands_only_selected_subtree_and_explicit_fields():
    core, doc = source()
    context = core.context(doc, ['group'], ['id','name','type','parent'])
    assert context['ids'] == ['group','lid']
    assert [row['id'] for row in context['elements']] == ['group','lid']
    assert all(set(row) == {'id','name','type','parent'} for row in context['elements'])
    assert 'PRIVATE BODY' not in str(context)
    assert 'vertices' not in str(context) and context['revision'] == 1
    assert context['summary']['elements'] == 3
    context['elements'][0]['name'] = 'not the source'
    assert doc['elements'][0]['name'] != 'not the source'


def test_selected_edits_and_new_children_cannot_change_unselected_parts():
    core, doc = source()
    scope = core.context(doc, ['lid'], ['id','name'])
    changed, _ = core.apply(doc, [dict(op='set', id='lid', changes=dict(name='New lid')),
        dict(op='add', id='band', type='box', parent='group')], 'change')
    # A new sibling under an unselected group is outside the approved selection.
    with pytest.raises(AppError, match='scope'):
        core.check_scope(doc, changed, scope['ids'])
    valid, _ = core.apply(doc, [dict(op='set', id='lid', changes=dict(name='New lid'))], 'ok')
    core.check_scope(doc, valid, scope['ids'])
    valid['elements'][next(i for i,e in enumerate(valid['elements']) if e['id']=='body')]['name']='bad'
    with pytest.raises(AppError, match='scope'):
        core.check_scope(doc, valid, scope['ids'])


def test_shared_material_and_model_metadata_are_protected_outside_scope():
    core, doc = source()
    changed = deepcopy(doc)
    changed['materials'][0]['roughness'] = .123
    with pytest.raises(AppError, match='scope'):
        core.check_scope(doc, changed, ['lid'])
    changed = deepcopy(doc)
    changed['name'] = 'renamed whole model'
    with pytest.raises(AppError, match='scope'):
        core.check_scope(doc, changed, ['lid'])
    core.check_scope(doc, changed, ['group','lid','body'])


@pytest.mark.parametrize('ids,fields', [(['missing'],['id']), (['lid'],['script']),
    (['lid'],[]), ([],['id']*50), ([{}],['id'])])
def test_invalid_scope_rejected_without_mutation(ids, fields):
    core, doc = source()
    before = deepcopy(doc)
    with pytest.raises(AppError):
        core.context(doc, ids, fields)
    assert doc == before
