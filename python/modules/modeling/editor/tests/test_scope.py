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


def test_meter_tile_schema_upgrade_is_allowed_only_when_legacy_shared_materials_stay_semantic():
    core, doc = source()
    doc, _ = core.apply(doc, [dict(op='material_add', material=dict(
        id='lidmat', name='Lid', color=[1,1,1,1], metallic=0, roughness=1)),
        dict(op='set', id='lid', changes=dict(material='lidmat'))], 'separate-material')
    changed, _ = core.apply(doc, [dict(op='material_texture', id='lidmat', texture=dict(
        path='res://art/wood.png', source=None, filter='nearest', repeat=True))], 'texture')
    core.check_scope(doc, changed, ['lid'])
    default = next(row for row in changed['materials'] if row['id'] == 'default')
    default['texture'] = dict(path='res://art/wood.png', source=None, filter='nearest',
                              repeat=True, uv_mode='meter_tile')
    with pytest.raises(AppError, match='Shared material'):
        core.check_scope(doc, changed, ['lid'])


def test_v2_scope_migration_does_not_allow_remapping_or_replacing_protected_texture():
    core, doc = source()
    old_binding = dict(path='res://art/old.png', source=None, filter='nearest', repeat=False)
    doc['schema_version'] = 2
    doc['materials'][0]['texture'] = old_binding
    doc, _ = core.apply(doc, [dict(op='material_add', material=dict(
        id='lidmat', name='Lid', color=[1,1,1,1], metallic=0, roughness=1)),
        dict(op='set', id='lid', changes=dict(material='lidmat'))], 'separate')
    changed, _ = core.apply(doc, [dict(op='material_texture', id='lidmat', texture=dict(
        path='res://art/new.png', source=None, filter='nearest', repeat=True))], 'upgrade')
    assert core.check_scope(doc, changed, ['lid']) == changed
    assert changed['materials'][0]['texture'] == dict(old_binding, uv_mode='legacy')
    for replacement in (None, dict(old_binding, path='res://art/other.png', uv_mode='legacy'),
                        dict(old_binding, repeat=True, uv_mode='meter_tile')):
        forged = deepcopy(changed)
        forged['materials'][0]['texture'] = replacement
        with pytest.raises(AppError, match='Shared material'):
            core.check_scope(doc, forged, ['lid'])


@pytest.mark.parametrize('ids,fields', [(['missing'],['id']), (['lid'],['script']),
    (['lid'],[]), ([],['id']*50), ([{}],['id'])])
def test_invalid_scope_rejected_without_mutation(ids, fields):
    core, doc = source()
    before = deepcopy(doc)
    with pytest.raises(AppError):
        core.context(doc, ids, fields)
    assert doc == before


def test_diagnostic_detail_projection_requires_fields_and_visible_parent_transforms():
    core,doc=source()
    report=core.diagnose(doc)
    fields=['id','name','geometry','position','basis','parent','pivot']
    selected=['lid','body']
    restricted=core.diagnostic_feedback(report,selected,['id'],doc)
    hidden_parent=core.diagnostic_feedback(report,selected,fields,doc)
    complete=core.diagnostic_feedback(report,['group','lid','body'],fields,doc)

    assert restricted['issues'][0]['details_omitted']
    assert 'name' not in restricted['issues'][0]
    assert 'point' not in hidden_parent['issues'][0]
    assert hidden_parent['issues'][0]['name']=='PRIVATE BODY'
    assert 'point' in complete['issues'][0] and 'normal' in complete['issues'][0]
    complete['issues'][0]['point'][0]=123
    assert report['issues'][0]['point'][0]!=123


def test_pair_diagnostics_are_hidden_unless_both_parts_are_in_scope():
    core=ModelingCore()
    report=dict(issues=[
        dict(code='primitive_error',element_id='a'),
        dict(code='coplanar_surface_overlap',element_id='a',other_element_id='b'),
        dict(code='coplanar_surface_overlap',element_id='a',other_element_id='private'),
        dict(code='surface_analysis_incomplete',severity='error',checked_pairs=250000)])
    partial=core.diagnostic_feedback(report,['a'],['id'])
    assert [row['code'] for row in partial['issues']]==[
        'primitive_error','surface_analysis_incomplete']
    assert partial['omitted_issues']==2
    complete=core.diagnostic_feedback(report,['a','b'],['id'])
    assert len(complete['issues'])==3
    assert complete['issues'][1]['other_element_id']=='b'
