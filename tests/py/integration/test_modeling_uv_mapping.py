"""Public-core UV contract: explicit migration, no geometry or PNG mutation."""
from copy import deepcopy
import math

import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.sessions.app import ModelingSessions

PNG = dict(path='res://tile.png', source=None, filter='nearest', repeat=True)
BOX_FACES = ('left/-X', 'right/+X', 'bottom/-Y', 'top/+Y', 'front/-Z', 'back/+Z')


def rule(rotation=0, flip_u=False, flip_v=False, tile_m=(1, 1)):
    return dict(rotation=rotation, flip_u=flip_u, flip_v=flip_v, tile_m=list(tile_m))


def operation(faces, id='default', **extra):
    return dict(op='material_uv', id=id, uv_mode='meter_tile', faces=faces, **extra)


def seed(kind='box', version=3, basis=None):
    core = ModelingCore()
    geometry = dict(size=[2, 1, .5]) if kind == 'box' else dict(radius=.5, height=2, segments=8)
    document, _ = core.apply(core.new('mapping'), [
        dict(op='add', id='parent', type='group', basis=basis or [1,0,0, 0,1,0, 0,0,1]),
        dict(op='add', id='part', type=kind, parent='parent', geometry=geometry),
        dict(op='material_add', material=dict(id='other', name='Other', color=[1,1,1,1], metallic=0, roughness=1)),
        dict(op='add', id='private', type='box', material='other', position=[8,0,0]),
    ], 'seed')
    document['schema_version'] = version
    if version >= 2:
        for material in document['materials']:
            material['texture'] = dict(PNG, **({'uv_mode':'meter_tile'} if version >= 3 else {}))
    return core, core.validate(document)


def mesh(core, document, id='part', relative_to='world'):
    return core.meshes(document, [id], relative_to=relative_to)['meshes'][0]


def geometry_signature(value):
    return {key:value[key] for key in ('vertices', 'normals', 'indices', 'front_face')}


@pytest.mark.parametrize('kind,face,vertices', [('box','front/-Z',range(16,20)),
                                               ('cylinder','side/2',range(8,12)),
                                               ('cylinder','bottom/-Y',range(32,41)),
                                               ('cylinder','top/+Y',range(41,50))])
@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
@pytest.mark.parametrize('flip_u,flip_v', [(False,False),(True,False),(False,True),(True,True)])
@pytest.mark.parametrize('tile', [(1,1), (.25,2)])
def test_per_face_orientation_density_changes_only_uvs(kind, face, vertices, rotation, flip_u, flip_v, tile):
    core, document = seed(kind)
    before = mesh(core, document)
    changed, _ = core.apply(document, [operation({face:rule(rotation,flip_u,flip_v,tile)})], 'uv')
    after = mesh(core, changed)
    assert geometry_signature(after) == geometry_signature(before)
    assert changed['schema_version'] == 4
    assert changed['elements'] == document['elements']
    for index, (u, v) in enumerate(before['uvs']):
        if index in vertices:
            rotated = {0:(u,v), 90:(-v,u), 180:(-u,-v), 270:(v,-u)}[rotation]
            expected = [rotated[0]*(-1 if flip_u else 1)/tile[0],
                        rotated[1]*(-1 if flip_v else 1)/tile[1]]
            assert after['uvs'][index] == pytest.approx(expected)
        else:
            assert after['uvs'][index] == before['uvs'][index]


def test_front_side_default_axes_and_separate_semantic_faces():
    core, document = seed()
    before = mesh(core, document)
    for face, offset, extent in [('front/-Z',16,(2,1)), ('left/-X',0,(.5,1)), ('top/+Y',12,(2,.5))]:
        uv = before['uvs'][offset:offset+4]
        assert {p[0] for p in uv} == {0, extent[0]}
        assert {p[1] for p in uv} == {0, extent[1]}
    changed, _ = core.apply(document, [operation({'front/-Z':rule(90), 'left/-X':rule(flip_v=True)})], 'two-faces')
    result = mesh(core, changed)
    assert result['uvs'][20:24] == before['uvs'][20:24]  # back is independent
    assert result['uvs'][4:8] == before['uvs'][4:8]      # right is independent
    assert core.diagnose(changed) == core.diagnose(document)


def test_mixed_primitives_share_matching_faces_not_unrelated_addresses():
    core, document = seed()
    document, _ = core.apply(document, [dict(op='add',id='cylinder',type='cylinder',
        position=[3,0,0],geometry=dict(radius=.5,height=2,segments=8))], 'mixed')
    box, cylinder = mesh(core,document), mesh(core,document,'cylinder')
    sides, _ = core.apply(document, [operation({'side/2':rule(90)})], 'side')
    assert mesh(core,sides) == box
    assert mesh(core,sides,'cylinder')['uvs'] != cylinder['uvs']
    caps, _ = core.apply(sides, [operation({'side/2':rule(90),'top/+Y':rule(270)})], 'top')
    shared_box, shared_cylinder = mesh(core,caps), mesh(core,caps,'cylinder')
    assert shared_box['uvs'][12:16] != box['uvs'][12:16]
    assert shared_box['uvs'][16:20] == box['uvs'][16:20]
    assert shared_cylinder['uvs'][41:50] != cylinder['uvs'][41:50]
    assert geometry_signature(shared_box) == geometry_signature(box)
    assert geometry_signature(shared_cylinder) == geometry_signature(cylinder)


@pytest.mark.parametrize('version', [1,2,3])
def test_loading_old_sources_preserves_bytes_uvs_and_explicit_upgrade_preserves_other_bindings(version):
    core, document = seed(version=version)
    raw = core.serialize(document)
    before = mesh(core, document)
    assert core.serialize(core.parse(raw)) == raw
    assert mesh(core, core.parse(raw)) == before
    operations = ([dict(op='material_texture', id='default', texture=PNG)] if version == 1 else [])
    changed, _ = core.apply(document, operations+[operation({'front/-Z':rule(90)})], 'explicit')
    assert changed['schema_version'] == 4
    assert core.serialize(document) == raw
    other = next(m for m in changed['materials'] if m['id']=='other')['texture']
    if version == 1:
        assert other is None
    else:
        assert other == dict(PNG, uv_mode='legacy' if version == 2 else 'meter_tile', uv_faces={})
    assert mesh(core, changed, 'private') == mesh(core, document, 'private')
    assert core.check_scope(document, changed, ['part']) == changed
    assert core.serialize(core.parse(core.serialize(changed))) == core.serialize(changed)


@pytest.mark.parametrize('version', [2,3])
def test_scope_upgrade_rejects_nonidentity_protected_mapping_or_any_binding_change(version):
    core, document = seed(version=version)
    changed, _ = core.apply(document, [operation({'front/-Z':rule(90)})], 'allowed')
    for change in ('mapping','path','mode','repeat','remove'):
        forged = deepcopy(changed)
        material = next(m for m in forged['materials'] if m['id']=='other')
        if change == 'mapping':
            material['texture'].update(uv_mode='meter_tile', uv_faces={'front/-Z':rule(90)})
        elif change == 'remove': material['texture'] = None
        else: material['texture'][{'path':'path','mode':'uv_mode','repeat':'repeat'}[change]] = {
            'path':'res://another.png','mode':'legacy' if version==3 else 'meter_tile','repeat':False}[change]
        with pytest.raises(AppError): core.check_scope(document, forged, ['part'])


def test_no_downgrade_or_other_mapping_reset_on_png_assignment_and_removal():
    core, document = seed()
    document, _ = core.apply(document, [operation({'front/-Z':rule(90)})], 'mapped')
    preserved = deepcopy(document['materials'][0])
    for texture in (dict(PNG,path='res://new.png'), None):
        changed, _ = core.apply(document, [dict(op='material_texture',id='other',texture=texture)], 'png')
        assert changed['schema_version'] == 4 and changed['materials'][0] == preserved
        binding = changed['materials'][1]['texture']
        assert binding is None or binding == dict(texture,uv_mode='meter_tile',uv_faces={})


@pytest.mark.parametrize('faces', [None, [], {'unknown':rule()}, {'side/128':rule()},
    {'side/01':rule()}, {'front/-Z':dict(rule(),extra=1)}, {'front/-Z':dict(rule(),rotation=True)},
    {'front/-Z':dict(rule(),rotation=45)}, {'front/-Z':dict(rule(),rotation=90.0)},
    {'front/-Z':dict(rule(),flip_u=1)}, {'front/-Z':dict(rule(),tile_m=[True,1])},
    {'front/-Z':dict(rule(),tile_m=[math.nan,1])}, {'front/-Z':dict(rule(),tile_m=[math.inf,1])},
    {'front/-Z':dict(rule(),tile_m=[.009,1])}, {'front/-Z':dict(rule(),tile_m=[1e6+1,1])},
    {'front/-Z':dict(rule(),tile_m=[1])}])
def test_invalid_mapping_is_atomic_even_after_a_valid_operation(faces):
    core, document = seed()
    raw = core.serialize(document)
    with pytest.raises(AppError):
        core.apply(document, [operation({'front/-Z':rule(90)}), operation(faces)], 'invalid')
    assert core.serialize(document) == raw


@pytest.mark.parametrize('change', [dict(uv_mode='legacy'),dict(uv_mode='unknown'),dict(extra=True)])
def test_operation_requires_explicit_supported_mode_and_strict_fields(change):
    core, document = seed()
    op = dict(operation({}), **change)
    with pytest.raises(AppError): core.apply(document, [op], 'invalid-mode')


def test_schema4_requires_explicit_mapping_unknown_future_rejected_and_no_png_is_not_available():
    core, document = seed()
    for version in (4,5,True):
        forged = dict(document,schema_version=version)
        with pytest.raises(AppError): core.validate(forged)
    core, blank = seed(version=1)
    with pytest.raises(AppError): core.apply(blank, [operation({})], 'no-texture')


def test_locked_material_users_and_shared_scope_are_not_bypassed():
    core, document = seed()
    shared, _ = core.apply(document, [dict(op='set',id='private',changes=dict(material='default'))], 'shared')
    candidate, _ = core.apply(shared, [operation({'front/-Z':rule(90)})], 'uv')
    with pytest.raises(AppError, match='Shared material'): core.check_scope(shared, candidate, ['part'])
    for id in ('part','parent','private'):
        locked, _ = core.apply(shared, [dict(op='set',id=id,changes=dict(locked=True))], 'lock')
        raw = core.serialize(locked)
        with pytest.raises(AppError, match='locked'): core.apply(locked, [operation({})], 'denied')
        assert core.serialize(locked) == raw
    context = core.context(candidate, ['part'], ['id','geometry'])
    assert context['materials'] == [] and 'uv_faces' not in str(context)


def test_full_format_atomic_batch_is_one_session_undo_redo_with_stale_conflict():
    core, original = seed(version=2)
    original['materials'][0]['texture']['repeat'] = False
    identity = dict(project_id='project',chat_id='chat',session_id='session',model_id='mapping')
    sessions = ModelingSessions.compose(core)
    session = sessions.session(original, identity)
    session.transact(identity,1,'uv',[operation({'front/-Z':rule(90)}),
        operation({'front/-Z':rule(270,True,True,(.25,2)), 'top/+Y':rule(180)})])
    changed = session.document
    assert changed['schema_version'] == 4 and changed['materials'][0]['texture']['repeat'] is True
    assert sessions.restore(sessions.checkpoint(session)).document == changed
    with pytest.raises(AppError, match='Stale'): session.transact(identity,1,'stale',[operation({})])
    session.history(identity,2,'undo','undo')
    assert session.document == dict(original,revision=3)
    session.history(identity,3,'redo','redo')
    assert session.document == dict(changed,revision=4)


@pytest.mark.parametrize('kind', ['box','cylinder'])
def test_composed_scale_shear_reflection_motion_and_export_use_one_uv_policy(kind):
    from python.modules.modeling.compiler.api import ModelCompiler
    core, document = seed(kind,basis=[-2,0,0, .6,3,0, .4,.2,4])
    face = 'front/-Z' if kind=='box' else 'side/2'
    document, _ = core.apply(document, [dict(op='set',id='part',changes=dict(basis=[1,.2,0,0,1,0,0,0,1])),
        dict(op='add',id='another',type='box',parent='parent',position=[3,0,0]),
        operation({face:rule(90,True,False,(.25,2))})], 'mapping')
    world = mesh(core, document)
    assert mesh(core, document, relative_to='parent')['uvs'] == world['uvs']
    exported = core.export_spec(document)
    assert next(r['mesh']['uvs'] for r in exported['elements'] if r['id']=='part') == world['uvs']
    assert all(set(r['texture']) == set(PNG) for r in exported['materials'] if r.get('texture'))
    compiled = ModelCompiler().compile(core,document,['parent'])
    surface = next(r['mesh']['surfaces'][0] for r in compiled['elements'] if r['type']=='mesh')
    source = core.meshes(document,['part','another'],relative_to='parent')['meshes']
    assert surface['uvs'] == [uv for row in source for uv in row['uvs']]
    moved, _ = core.apply(document, [dict(op='transform',ids=['parent'],kind='rotate',space='world',value=[13,29,-7]),
        dict(op='transform',ids=['parent'],kind='translate',space='world',value=[10,-3,7])], 'motion')
    for before, after in zip(world['uvs'],mesh(core,moved)['uvs']): assert after == pytest.approx(before)


def test_density_derived_uv_budget_refuses_before_edit_or_loading_not_at_native_publication():
    core, document = seed()
    huge, _ = core.apply(document,[dict(op='set',id='part',changes=dict(geometry=dict(size=[1e6,1,1])))], 'huge')
    raw = core.serialize(huge)
    with pytest.raises(AppError, match='UV'):
        core.apply(huge,[operation({'front/-Z':rule(tile_m=(.01,1))})], 'overflow')
    assert core.serialize(huge) == raw
    mapped, _ = core.apply(document,[operation({'front/-Z':rule(tile_m=(.01,1))})], 'valid')
    with pytest.raises(AppError, match='UV'):
        core.apply(mapped,[dict(op='set',id='part',changes=dict(geometry=dict(size=[1e6,1,1])))], 'grow')
    forged = deepcopy(mapped)
    next(e for e in forged['elements'] if e['id']=='part')['geometry']['size'] = [1e6,1,1]
    with pytest.raises(AppError, match='UV'): core.validate(forged)
