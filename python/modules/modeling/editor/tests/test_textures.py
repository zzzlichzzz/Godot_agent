"""Versioned texture migration, physical UV mapping and legacy UV seams."""
import copy
import math
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.domain.document import new_document, validate
from python.modules.modeling.editor.domain.operations import apply_batch
from python.modules.modeling.editor.domain.mesh import inspect, primitive
from python.modules.modeling.editor.domain.query import read
from python.modules.modeling.editor.app import ModelingCore

TEXTURE = dict(path='res://art/wood.png', source='res://art/wood.gagraphics.json', filter='nearest', repeat=True)


def test_material_query_exposes_detached_texture_and_preserves_v1_default_fields():
    original = new_document('model')
    assert 'texture' not in read(original, view='materials')['items'][0]
    assert read(original, view='materials', fields=['id', 'texture'])['items'] == [dict(id='default', texture=None)]
    changed, _ = apply_batch(original, [dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    rows = read(changed, view='materials')['items']
    assert rows[0]['texture'] == dict(TEXTURE, uv_mode='meter_tile')
    rows[0]['texture']['path'] = 'res://other.png'
    assert changed['materials'][0]['texture'] == dict(TEXTURE, uv_mode='meter_tile')
    assert read(changed, view='materials', fields=['texture'])['items'] == [dict(texture=dict(TEXTURE, uv_mode='meter_tile'))]


def test_explicit_texture_upgrade_retains_old_source_and_materials():
    original = new_document('model')
    changed, _ = apply_batch(original, [dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    assert original['schema_version'] == 1 and 'texture' not in original['materials'][0]
    assert changed['schema_version'] == 3
    assert changed['materials'][0]['texture'] == dict(TEXTURE, uv_mode='meter_tile')
    assert validate(changed) == changed
    forged = copy.deepcopy(original); forged['materials'][0]['texture'] = TEXTURE
    with pytest.raises(AppError): validate(forged)
    for path in ('../wood.png', 'res://../wood.png', 'https://host/x.png', 'res://addons/../x.png', 'res://x.gd'):
        bad = dict(TEXTURE, path=path)
        with pytest.raises(AppError): apply_batch(original, [dict(op='material_texture', id='default', texture=bad)], 'bad')
    with pytest.raises(AppError, match='texture repeat'):
        apply_batch(original, [dict(op='material_texture', id='default',
                                    texture=dict(TEXTURE, repeat=False))], 'non-repeating')


def test_meter_tile_upgrade_keeps_existing_texture_mapping_legacy():
    original = new_document('model')
    original['schema_version'] = 2
    original['materials'][0]['texture'] = dict(TEXTURE, path='res://art/old.png')
    original = validate(original)
    changed, _ = apply_batch(original, [
        dict(op='material_add', material=dict(id='new', name='New', color=[1,1,1,1], metallic=0, roughness=1)),
        dict(op='material_texture', id='new', texture=TEXTURE)], 'upgrade')
    assert original['schema_version'] == 2
    assert changed['schema_version'] == 3
    textures = {row['id']:row['texture'] for row in changed['materials']}
    assert textures['default'] == dict(TEXTURE, path='res://art/old.png', uv_mode='legacy')
    assert textures['new'] == dict(TEXTURE, uv_mode='meter_tile')
    assert validate(changed) == changed


def test_meter_tile_box_uvs_are_metres_along_stable_face_axes_and_parent_scale():
    core = ModelingCore()
    doc, _ = core.apply(core.new('scaled'), [
        dict(op='add', id='parent', type='group', basis=[2,0,0, 0,3,0, 0,0,4]),
        dict(op='add', id='box', type='box', parent='parent', geometry=dict(size=[2,1,.5])),
        dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    mesh = core.meshes(doc, ['box'])['meshes'][0]
    # +Z/-Z faces: U follows X (2 m × parent scale 2); V follows Y (1 m × 3).
    front = [(p, uv) for p,n,uv in zip(mesh['vertices'],mesh['normals'],mesh['uvs']) if abs(n[2]) > .99]
    assert {round(uv[0], 8) for _,uv in front} == {0,4}
    assert {round(uv[1], 8) for _,uv in front} == {0,3}
    # +X/-X side faces: U follows Z (0.5 m × parent scale 4), not the vertical axis.
    side = [(p, uv) for p,n,uv in zip(mesh['vertices'],mesh['normals'],mesh['uvs']) if abs(n[0]) > .99]
    assert {round(uv[0], 8) for _,uv in side} == {0,2}
    assert {round(uv[1], 8) for _,uv in side} == {0,3}
    top = [(p, uv) for p,n,uv in zip(mesh['vertices'],mesh['normals'],mesh['uvs']) if abs(n[1]) > .99]
    assert {round(uv[0], 8) for _,uv in top} == {0,4}
    assert {round(uv[1], 8) for _,uv in top} == {0,2}


def test_meter_tile_box_preserves_closed_outward_face_winding():
    core = ModelingCore()
    doc, _ = core.apply(core.new('winding'), [
        dict(op='add', id='box', type='box', geometry=dict(size=[2,1,.8])),
        dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    mesh = core.meshes(doc, ['box'])['meshes'][0]
    assert inspect(mesh) == []


def test_meter_tile_cylinder_uvs_use_transformed_polygon_perimeter_and_height():
    core = ModelingCore()
    doc, _ = core.apply(core.new('cylinder'), [
        dict(op='add', id='parent', type='group', basis=[2,0,0, 0,3,0, 0,0,4]),
        dict(op='add', id='c', type='cylinder', parent='parent', geometry=dict(radius=.5,height=2,segments=4)),
        dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    mesh = core.meshes(doc, ['c'])['meshes'][0]
    side_uvs = [uv for p,n,uv in zip(mesh['vertices'],mesh['normals'],mesh['uvs']) if abs(n[1]) < .5]
    expected_perimeter = 4 * ((2*.5)**2 + (4*.5)**2) ** .5
    assert max(uv[0] for uv in side_uvs) == pytest.approx(expected_perimeter)
    assert {uv[1] for uv in side_uvs} == {0,6}
    cap_uvs = [uv for n,uv in zip(mesh['normals'],mesh['uvs']) if abs(n[1]) > .99]
    assert min(uv[0] for uv in cap_uvs) == pytest.approx(-.5)
    assert max(uv[0] for uv in cap_uvs) == pytest.approx(1.5)
    assert min(uv[1] for uv in cap_uvs) == pytest.approx(-1.5)
    assert max(uv[1] for uv in cap_uvs) == pytest.approx(2.5)


def test_export_and_native_mesh_share_meter_tile_uvs_and_serializer_binding_stays_compatible():
    core = ModelingCore()
    doc, _ = core.apply(core.new('export'), [
        dict(op='add', id='parent', type='group', basis=[2,0,0, 0,3,0, 0,0,4]),
        dict(op='add', id='box', type='box', parent='parent', geometry=dict(size=[2,1,.5])),
        dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    native = core.meshes(doc, ['box'])['meshes'][0]
    exported = core.export_spec(doc)
    exported_mesh = next(row['mesh'] for row in exported['elements'] if row['id']=='box')
    assert exported_mesh['uvs'] == native['uvs']
    assert exported['materials'][0]['texture'] == TEXTURE


@pytest.mark.parametrize('version', [1, 2])
def test_texture_migration_undo_redo_restores_schema_bindings_and_legacy_mesh(version):
    core = ModelingCore()
    original, _ = core.apply(core.new('history'), [
        dict(op='add', id='box', type='box'),
        dict(op='material_add', material=dict(id='new', name='New', color=[1,1,1,1],
                                            metallic=0, roughness=1))], 'seed')
    if version == 2:
        original['schema_version'] = 2
        original['materials'][0]['texture'] = dict(TEXTURE, repeat=False)
    original = core.validate(original)
    identity = dict(project_id='project', chat_id='chat', session_id='session', model_id='history')
    session = core.session(original, identity)
    before_mesh = core.meshes(original, ['box'])
    session.transact(identity, 1, 'assign', [dict(op='material_texture', id='new', texture=TEXTURE)])
    changed = session.document
    assert changed['schema_version'] == 3
    assert changed['materials'][1]['texture'] == dict(TEXTURE, uv_mode='meter_tile')
    assert core.meshes(changed, ['box'])['meshes'] == before_mesh['meshes']
    assert core.serialize(core.parse(core.serialize(changed))) == core.serialize(changed)
    session.history(identity, 2, 'undo', 'undo')
    assert session.document == dict(original, revision=3)
    session.history(identity, 3, 'redo', 'redo')
    assert session.document == dict(changed, revision=4)


@pytest.mark.parametrize('kind,geometry', [
    ('box', dict(size=[2,1,.5])), ('cylinder', dict(radius=.5,height=2,segments=8))])
@pytest.mark.parametrize('basis', [
    [-2,0,0, 0,3,0, 0,0,4], [2,0,0, .6,3,0, .4,.2,4]])
def test_meter_uv_edges_and_winding_under_reflected_or_sheared_parent(kind, geometry, basis):
    core = ModelingCore()
    doc, _ = core.apply(core.new('affine'), [
        dict(op='add', id='parent', type='group', basis=basis),
        dict(op='add', id='part', type=kind, parent='parent', geometry=geometry),
        dict(op='material_texture', id='default', texture=TEXTURE)], 'seed')
    mesh = core.meshes(doc, ['part'])['meshes'][0]
    assert inspect(mesh) == []
    exported = next(row['mesh'] for row in core.export_spec(doc)['elements'] if row['id'] == 'part')
    assert exported['uvs'] == mesh['uvs']
    side_vertices = 24 if kind == 'box' else geometry['segments']*4
    # Each primitive side's U/V edge length is measured independently in world metres.
    for start in range(0, side_vertices, 4):
        for left, right in ((start,start+1), (start+1,start+2)):
            assert math.dist(mesh['uvs'][left], mesh['uvs'][right]) == pytest.approx(
                math.dist(mesh['vertices'][left], mesh['vertices'][right]))
    moved, _ = core.apply(doc, [
        dict(op='transform', ids=['parent'], kind='rotate', space='world', value=[.3,.7,-.2]),
        dict(op='transform', ids=['parent'], kind='translate', space='world', value=[10,-3,7])], 'move')
    moved_mesh = core.meshes(moved, ['part'])['meshes'][0]
    assert inspect(moved_mesh) == []
    for before, after in zip(mesh['uvs'], moved_mesh['uvs']):
        assert after == pytest.approx(before)


def test_texture_removal_from_v1_is_no_migration_and_invalid_mode_is_atomic():
    core = ModelingCore()
    original = core.new('invalid')
    changed, _ = core.apply(original, [dict(op='material_texture', id='default', texture=None)], 'remove')
    assert changed == dict(original, revision=1)
    for binding in (dict(TEXTURE, uv_mode='unknown'), dict(TEXTURE, repeat=False)):
        before = core.serialize(original)
        with pytest.raises(AppError):
            core.apply(original, [dict(op='material_texture', id='default', texture=binding)], 'invalid')
        assert core.serialize(original) == before


@pytest.mark.parametrize('kind,geometry', [('box', dict(size=[1,1,1])), ('cylinder', dict(radius=1, height=2, segments=8))])
def test_uvs_cover_every_vertex_and_preserve_cylinder_seam(kind, geometry):
    mesh = primitive(dict(type=kind, geometry=geometry))
    assert len(mesh['uvs']) == len(mesh['vertices']) == len(mesh['normals'])
    assert all(len(uv) == 2 and all(0 <= v <= 1 for v in uv) for uv in mesh['uvs'])
    assert {uv[0] for uv in mesh['uvs']} >= {0, 1}
    if kind == 'cylinder':
        assert mesh['uvs'][0] == [0, 1] and mesh['uvs'][29] == [1, 1]
