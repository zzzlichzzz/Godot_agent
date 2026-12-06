"""Public-core contract for authored indexed polygons, not render buffers."""
from copy import deepcopy

import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.editor.domain.mesh import triangle_faces, transformed
from python.modules.modeling.compiler.api import ModelCompiler


def polygon():
    positions = [(0, 0), (2, 0), (2, 2), (1, 1), (0, 2)]
    return {
        'vertices': [dict(id=f'v{i}', position=[x, 0, z]) for i, (x, z) in enumerate(positions)],
        'faces': [dict(id='f0', material='default', uv_island='island0', corners=[
            dict(id=f'c{i}', vertex=f'v{i}', uv=[x, z]) for i, (x, z) in enumerate(positions)])],
        'uv_islands': [dict(id='island0', faces=['f0'])],
    }


def add_mesh(geometry=None):
    return dict(op='add', id='panel', type='mesh', geometry=geometry or polygon())


def create_mesh(geometry=None):
    core = ModelingCore()
    source = core.new('mesh-contract')
    original = deepcopy(source)
    document, receipt = core.apply(source, [
        dict(op='upgrade_schema', version=5), add_mesh(geometry)], 'mesh-create')
    return core, original, document, receipt


def test_schema_five_indexed_mesh_is_canonical_and_triangles_keep_source_provenance():
    core, _, document, receipt = create_mesh()
    assert document['schema_version'] == 5 and document['revision'] == 1
    assert receipt['affected_ids'] == ['panel']
    assert core.parse(core.serialize(document)) == document
    result = core.meshes(document, ['panel'])['meshes'][0]
    assert len(result['indices']) == 9
    assert len(result['provenance']) == 3
    assert all(row['face_id'] == 'f0' for row in result['provenance'])
    assert all(len(row['corner_ids']) == 3 for row in result['provenance'])
    assert core.diagnose(document)['valid']


def test_mesh_component_edits_are_stable_local_atomic_and_reopenable():
    core, _, document, _ = create_mesh()
    moved, receipt = core.apply(document, [dict(op='mesh_vertex_set', id='panel',
        vertex_id='v3', position=[1, 0, .8])], 'move-v3')
    assert receipt['revision'] == 2 and receipt['affected_ids'] == ['panel']
    face = moved['elements'][0]['geometry']['faces'][0]
    assert face['id'] == 'f0' and [corner['id'] for corner in face['corners']] == [f'c{i}' for i in range(5)]
    uv_changed, _ = core.apply(moved, [dict(op='mesh_corner_uv_set', id='panel',
        corner_id='c3', uv=[1.25, .8])], 'uv-c3')
    identity = dict(project_id='test-project', chat_id='test-chat', session_id='test-session',
                    model_id=uv_changed['model_id'])
    reopened = core.reopen(core.checkpoint(core.session(uv_changed, identity)), 'reopened-session')
    assert reopened.document == uv_changed
    assert reopened.document['elements'][0]['geometry']['faces'][0]['corners'][3]['uv'] == [1.25, .8]
    with pytest.raises(AppError):
        core.apply(uv_changed, [dict(op='mesh_vertex_set', id='panel',
            vertex_id='missing', position=[0, 0, 0])], 'bad-vertex')
    assert uv_changed['revision'] == 3


def test_topology_reads_are_addressed_and_paged():
    core, _, document, _ = create_mesh()
    first = core.read(document, view='topology', ids=['panel'], component='vertices', limit=2)
    assert first['revision'] == 1 and first['total'] == 5 and first['next_offset'] == 2
    second = core.read(document, view='topology', ids=['panel'], component='vertices', offset=2, limit=2)
    assert [row['id'] for row in first['items'] + second['items']] == ['v0', 'v1', 'v2', 'v3']
    faces = core.read(document, view='topology', ids=['panel'], component='faces')
    assert faces['items'][0]['id'] == 'f0' and len(faces['items'][0]['corner_ids']) == 5
    with pytest.raises(AppError):
        core.read(document, view='topology', ids=None, component='vertices')


@pytest.mark.parametrize('change', [
    lambda g: g['vertices'][0].update(position=[0, .1, 0]),
    lambda g: g['faces'][0]['corners'].__setitem__(2, dict(id='c2', vertex='v99', uv=[2, 2])),
    lambda g: g['faces'][0]['corners'].__setitem__(3, dict(id='c3', vertex='v2', uv=[2, 0])),
    lambda g: g['faces'][0].update(material='missing'),
    lambda g: g.update(uv_islands=[]),
])
def test_invalid_topology_refuses_atomically(change):
    core = ModelingCore()
    source = core.new('invalid-mesh')
    before = deepcopy(source)
    geometry = polygon()
    change(geometry)
    with pytest.raises(AppError):
        core.apply(source, [dict(op='upgrade_schema', version=5), add_mesh(geometry)], 'invalid')
    assert source == before


def test_uv_island_shared_edge_requires_matching_endpoint_uvs():
    geometry = {
        'vertices': [dict(id=f'v{i}', position=[x, 0, z]) for i, (x, z) in enumerate(
            [(0, 0), (1, 0), (1, 1), (0, 1), (2, 0), (2, 1)])],
        'faces': [
            dict(id='left', material='default', uv_island='island', corners=[
                dict(id=f'l{i}', vertex=f'v{v}', uv=uv) for i, (v, uv) in enumerate(
                    [(0, [0, 0]), (1, [1, 0]), (2, [1, 1]), (3, [0, 1])])]),
            dict(id='right', material='default', uv_island='island', corners=[
                dict(id=f'r{i}', vertex=f'v{v}', uv=uv) for i, (v, uv) in enumerate(
                    [(1, [1, 0]), (4, [2, 0]), (5, [2, 1]), (2, [1, 1])])]),
        ],
        'uv_islands': [dict(id='island', faces=['left', 'right'])],
    }
    create_mesh(geometry)
    geometry['faces'][1]['corners'][0]['uv'] = [1.1, 0]
    core = ModelingCore()
    with pytest.raises(AppError):
        core.apply(core.new('uv-seam'), [dict(op='upgrade_schema', version=5), add_mesh(geometry)], 'seam')


def test_uv_island_must_be_connected_and_membership_unique():
    geometry = {
        'vertices': [dict(id=f'v{i}', position=[x, 0, z]) for i, (x, z) in enumerate(
            [(0, 0), (1, 0), (0, 1), (3, 0), (4, 0), (3, 1)])],
        'faces': [
            dict(id='left', material='default', uv_island='island', corners=[
                dict(id=f'a{i}', vertex=f'v{v}', uv=uv) for i, (v, uv) in enumerate(
                    [(0, [0, 0]), (1, [1, 0]), (2, [0, 1])])]),
            dict(id='right', material='default', uv_island='island', corners=[
                dict(id=f'b{i}', vertex=f'v{v}', uv=uv) for i, (v, uv) in enumerate(
                    [(3, [0, 0]), (4, [1, 0]), (5, [0, 1])])]),
        ],
        'uv_islands': [dict(id='island', faces=['left', 'right'])],
    }
    core = ModelingCore()
    source = core.new('disconnected-island')
    with pytest.raises(AppError):
        core.apply(source, [dict(op='upgrade_schema', version=5), add_mesh(geometry)], 'disconnected')
    geometry['uv_islands'][0]['faces'] = ['left', 'left']
    with pytest.raises(AppError):
        core.apply(source, [dict(op='upgrade_schema', version=5), add_mesh(geometry)], 'duplicate-island-face')


def test_mesh_component_numeric_inputs_refuse_oversized_integer_without_exception_escape():
    geometry = polygon()
    geometry['vertices'][0]['position'][0] = 10 ** 10000
    core = ModelingCore()
    with pytest.raises(AppError):
        core.apply(core.new('huge-integer'), [dict(op='upgrade_schema', version=5), add_mesh(geometry)], 'huge')


def test_ordinary_mesh_export_uses_new_strict_version_not_compiler_mesh_row():
    core, _, document, _ = create_mesh()
    spec = core.export_spec(document)
    row = next(item for item in spec['elements'] if item['id'] == 'panel')
    assert spec['schema_version'] == 3 and row['type'] == 'editable_mesh'
    assert 'provenance' not in row['mesh']['surfaces'][0]
    assert all('material' in surface for surface in row['mesh']['surfaces'])


def _triangle(prefix, material='default'):
    return dict(vertices=[dict(id=f'{prefix}v{i}', position=p) for i, p in enumerate(
        ([0, 0, 0], [1, 0, 0], [0, 0, 1]))],
        faces=[dict(id=f'{prefix}face', material=material, uv_island=f'{prefix}island', corners=[
            dict(id=f'{prefix}c{i}', vertex=f'{prefix}v{i}', uv=uv)
            for i, uv in enumerate(([0, 0], [1, 0], [0, 1]))])],
        uv_islands=[dict(id=f'{prefix}island', faces=[f'{prefix}face'])])


def test_static_batch_accepts_opaque_editable_mesh_surfaces_without_losing_materials():
    core = ModelingCore()
    document = core.new('editable-static')
    document, _ = core.apply(document, [dict(op='upgrade_schema', version=5),
        dict(op='add', id='static', type='group'),
        dict(op='material_add', material=dict(id='brass', name='Brass', color=[1, 1, 1, 1], metallic=.7, roughness=.3)),
        dict(op='add', id='wood_part', type='mesh', parent='static', geometry=_triangle('wood')),
        dict(op='add', id='brass_part', type='mesh', parent='static', geometry=_triangle('brass', 'brass'))], 'two-meshes')
    compiled = ModelCompiler().compile(core, document, ['static'])
    row = next(item for item in compiled['elements'] if item['type'] == 'mesh')
    assert row['source_ids'] == ['wood_part', 'brass_part']
    assert [surface['material'] for surface in row['mesh']['surfaces']] == ['brass', 'default']
    assert sum(len(surface['indices']) for surface in row['mesh']['surfaces']) == 6


def test_face_addresses_follow_material_grouped_render_order_and_reflection_provenance():
    core = ModelingCore()
    parts = [_triangle('first'), _triangle('brass', 'brass'), _triangle('last')]
    geometry = dict(vertices=[v for part in parts for v in part['vertices']],
                    faces=[f for part in parts for f in part['faces']],
                    uv_islands=[i for part in parts for i in part['uv_islands']])
    document, _ = core.apply(core.new('face-order'), [
        dict(op='upgrade_schema', version=5),
        dict(op='material_add', material=dict(id='brass', name='Brass', color=[1,1,1,1], metallic=0, roughness=.5)),
        dict(op='add', id='mesh', type='mesh', geometry=geometry)], 'seed')
    element = document['elements'][0]
    rendered = core.meshes(document, ['mesh'])['meshes'][0]
    expected = [row['face_id'] for row in rendered['provenance']]
    assert expected == ['firstface', 'lastface', 'brassface']
    assert triangle_faces(element) == expected

    reflected = transformed(element, ([[-1,0,0, 0,1,0, 0,0,1], [0,0,0]]))
    assert [row['face_id'] for row in reflected['provenance']] == expected
    assert [row for surface in reflected['surfaces'] for row in surface['provenance']] == reflected['provenance']
    for before, after in zip(rendered['provenance'], reflected['provenance']):
        assert after['face_id'] == before['face_id']
        assert after['corner_ids'] == [before['corner_ids'][0], before['corner_ids'][2], before['corner_ids'][1]]


def test_context_geometry_keeps_primitive_geometry_without_exposing_editable_mesh_topology():
    core = ModelingCore()
    document, _ = core.apply(core.new('context-geometry'), [
        dict(op='upgrade_schema', version=5), dict(op='add', id='primitive', type='box'),
        dict(op='add', id='mesh', type='mesh', geometry=_triangle('mesh'))], 'seed')
    primitive = core.context(document, ['primitive'], ['geometry'])
    assert primitive['elements'] == [{'geometry':document['elements'][0]['geometry']}]
    mixed = core.context(document, ['primitive','mesh'], ['geometry'])
    assert mixed['ids'] == ['mesh','primitive']
    assert mixed['elements'] == [{'geometry':document['elements'][0]['geometry']}, {}]


def test_editable_mesh_with_any_transparent_face_is_not_static_batch_eligible():
    core = ModelingCore()
    document = core.new('transparent-editable-static')
    doc, _ = core.apply(document, [dict(op='upgrade_schema', version=5),
        dict(op='add', id='static', type='group'),
        dict(op='material_add', material=dict(id='glass', name='Glass', color=[1, 1, 1, .5], metallic=0, roughness=.5)),
        dict(op='add', id='solid', type='box', parent='static'),
        dict(op='add', id='glass_part', type='mesh', parent='static', geometry=_triangle('glass', 'glass'))], 'mixed-transparency')
    with pytest.raises(AppError):
        ModelCompiler().groups(core, doc, ['static'])
