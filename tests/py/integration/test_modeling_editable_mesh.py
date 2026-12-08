"""Public-core contract for authored indexed polygons, not render buffers."""
from copy import deepcopy

import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.editor.domain.mesh import triangle_faces, transformed
from python.modules.modeling.compiler.api import ModelCompiler
from python.modules.modeling.sessions.app import ModelingSessions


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


def cube_geometry():
    positions = [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                 (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
    # Inward source winding becomes outward render winding under Godot's
    # clockwise-front convention. Every shared source edge is opposite-directed.
    loops = {'z_minus':[0,1,2,3], 'z_plus':[4,7,6,5], 'x_minus':[0,3,7,4],
             'x_plus':[1,5,6,2], 'y_minus':[0,4,5,1], 'y_plus':[3,2,6,7]}
    faces = []
    for face_id, loop in loops.items():
        faces.append(dict(id=face_id, material='default', uv_island=f'island_{face_id}',
            corners=[dict(id=f'{face_id}_c{i}', vertex=f'v{vertex}', uv=uv)
                     for i, (vertex, uv) in enumerate(zip(loop, ([0,0],[1,0],[1,1],[0,1])))]))
    return dict(vertices=[dict(id=f'v{i}', position=list(point)) for i, point in enumerate(positions)],
                faces=faces,
                uv_islands=[dict(id=f'island_{face_id}', faces=[face_id]) for face_id in loops])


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
    sessions = ModelingSessions.compose(core)
    reopened = sessions.reopen(sessions.checkpoint(sessions.session(uv_changed, identity)), 'reopened-session')
    assert reopened.document == uv_changed
    assert reopened.document['elements'][0]['geometry']['faces'][0]['corners'][3]['uv'] == [1.25, .8]
    with pytest.raises(AppError):
        core.apply(uv_changed, [dict(op='mesh_vertex_set', id='panel',
            vertex_id='missing', position=[0, 0, 0])], 'bad-vertex')
    assert uv_changed['revision'] == 3


def test_mesh_extrude_creates_editable_prism_and_preserves_base_corner_identity():
    core, _, document, _ = create_mesh()
    request = [dict(op='mesh_extrude', id='panel', face_id='f0', distance=.25)]
    extruded, receipt = core.apply(document, request, 'extrude-panel')
    geometry = extruded['elements'][0]['geometry']
    repeated, _ = core.apply(document, request, 'extrude-panel')
    assert repeated == extruded
    assert receipt['revision'] == 2 and receipt['affected_ids'] == ['panel']
    assert len(geometry['vertices']) == 10 and len(geometry['faces']) == 7
    assert [corner['id'] for corner in geometry['faces'][0]['corners']] == ['c0','c4','c3','c2','c1']
    assert {corner['id'] for corner in geometry['faces'][0]['corners']} == {f'c{i}' for i in range(5)}
    assert all(vertex['position'][1] == pytest.approx(.25)
               for vertex in geometry['vertices'] if vertex['id'] not in {f'v{i}' for i in range(5)})
    assert len(geometry['uv_islands']) == 4
    assert core.diagnose(extruded)['valid']
    assert len(core.meshes(extruded, ['panel'])['meshes'][0]['provenance']) == 16


def test_mesh_extrude_replaces_face_of_closed_mesh_and_keeps_adjacent_topology_valid():
    core = ModelingCore()
    document = core.new('extrude-closed')
    source, _ = core.apply(document, [dict(op='upgrade_schema', version=5),
        dict(op='add', id='cube', type='mesh', geometry=cube_geometry())], 'cube')
    result, _ = core.apply(source, [dict(op='mesh_extrude', id='cube',
        face_id='z_plus', distance=.3)], 'extrude-face')
    geometry = result['elements'][0]['geometry']
    assert len(geometry['vertices']) == 12 and len(geometry['faces']) == 10
    assert 'z_plus' not in {face['id'] for face in geometry['faces']}
    assert core.diagnose(result)['valid']
    assert core.read(result, view='topology', ids=['cube'], component='faces')['total'] == 10


def test_mesh_inset_preserves_selected_face_identity_and_creates_editable_ring():
    core, _, document, _ = create_mesh()
    request = [dict(op='mesh_inset', id='panel', face_id='f0', distance=.15)]
    inset, receipt = core.apply(document, request, 'inset-panel')
    repeated, _ = core.apply(document, request, 'inset-panel')
    geometry = inset['elements'][0]['geometry']
    assert inset == repeated
    assert receipt['revision'] == 2 and receipt['affected_ids'] == ['panel']
    assert len(geometry['vertices']) == 10 and len(geometry['faces']) == 6
    assert sum(len(face['corners']) for face in geometry['faces']) == 25
    cap = next(face for face in geometry['faces'] if face['id'] == 'f0')
    sides = [face for face in geometry['faces'] if face['id'] != 'f0']
    assert len(cap['corners']) == 5 and len(sides) == 5
    assert {corner['id'] for face in sides for corner in face['corners']} >= {f'c{i}' for i in range(5)}
    assert geometry['uv_islands'][0]['id'] == 'island0'
    assert set(geometry['uv_islands'][0]['faces']) == {face['id'] for face in geometry['faces']}
    assert core.diagnose(inset)['valid']
    assert len(core.meshes(inset, ['panel'])['meshes'][0]['provenance']) == 13


def test_mesh_inset_replaces_closed_face_without_breaking_adjacent_edges():
    core = ModelingCore()
    document = core.new('inset-closed')
    source, _ = core.apply(document, [dict(op='upgrade_schema', version=5),
        dict(op='add', id='cube', type='mesh', geometry=cube_geometry())], 'cube')
    result, _ = core.apply(source, [dict(op='mesh_inset', id='cube',
        face_id='z_plus', distance=.2)], 'inset-face')
    geometry = result['elements'][0]['geometry']
    assert len(geometry['vertices']) == 12 and len(geometry['faces']) == 10
    assert {'z_plus','z_minus','x_minus','x_plus','y_minus','y_plus'} <= {
        face['id'] for face in geometry['faces']}
    assert core.diagnose(result)['valid']


def test_mesh_inset_preserves_authored_uv_continuity_for_a_shared_island():
    core = ModelingCore()
    geometry = deepcopy(cube_geometry())
    x_plus = next(face for face in geometry['faces'] if face['id'] == 'x_plus')
    x_plus['uv_island'] = 'island_z_plus'
    x_plus['corners'][1]['uv'] = [0,1]
    x_plus['corners'][2]['uv'] = [1,1]
    x_plus['corners'][0]['uv'] = [0,0]
    x_plus['corners'][3]['uv'] = [1,0]
    next(island for island in geometry['uv_islands'] if island['id'] == 'island_z_plus')['faces'].append('x_plus')
    geometry['uv_islands'] = [island for island in geometry['uv_islands'] if island['id'] != 'island_x_plus']
    source, _ = core.apply(core.new('shared-inset'), [dict(op='upgrade_schema', version=5),
        dict(op='add', id='cube', type='mesh', geometry=geometry)], 'shared')
    inset, _ = core.apply(source, [dict(op='mesh_inset', id='cube',
        face_id='z_plus', distance=.2)], 'shared-face-inset')
    result_geometry = inset['elements'][0]['geometry']
    assert all(face['uv_island'] == 'island_z_plus' for face in result_geometry['faces']
               if face['id'] == 'z_plus' or face['id'].startswith('e_'))
    assert core.diagnose(inset)['valid']


@pytest.mark.parametrize('face_id,distance', [('missing',.2), ('f0',0), ('f0',-.2), ('f0',1.2)])
def test_mesh_inset_rejects_missing_nonpositive_and_collapsing_requests_atomically(face_id,distance):
    core, _, document, _ = create_mesh()
    before = deepcopy(document)
    with pytest.raises(AppError):
        core.apply(document, [dict(op='mesh_inset', id='panel', face_id=face_id,
            distance=distance)], 'bad-inset')
    assert document == before


def test_mesh_bevel_builds_a_bounded_planar_ring_with_repeatable_component_ids():
    core, _, document, _ = create_mesh()
    request = [dict(op='mesh_bevel', id='panel', face_id='f0', distance=.15, depth=.05)]
    beveled, _ = core.apply(document, request, 'bevel-panel')
    repeated, _ = core.apply(document, request, 'bevel-panel')
    geometry = beveled['elements'][0]['geometry']
    assert beveled == repeated
    assert len(geometry['faces']) == 6 and len(geometry['vertices']) == 10
    assert core.diagnose(beveled)['valid']
    with pytest.raises(AppError):
        core.apply(document, [dict(op='mesh_bevel', id='panel', face_id='f0',
                                   distance=.15, depth=float('nan'))], 'bad-bevel')


def test_mesh_split_uses_only_a_valid_authored_diagonal_and_preserves_face_scope_atomically():
    core, _, document, _ = create_mesh()
    result, _ = core.apply(document, [dict(op='mesh_split', id='panel', face_id='f0',
        corner_a='c1', corner_b='c3')], 'split-panel')
    geometry = result['elements'][0]['geometry']
    assert len(geometry['faces']) == 2
    assert 'f0' in {face['id'] for face in geometry['faces']}
    assert core.diagnose(result)['valid']
    before = deepcopy(document)
    with pytest.raises(AppError):
        core.apply(document, [dict(op='mesh_split', id='panel', face_id='f0',
            corner_a='c0', corner_b='c2')], 'split-through-concave-corner')
    assert document == before


def test_mesh_bridge_connects_two_open_equal_boundaries_with_stable_geometry():
    points = [(-1,0,-1),(1,0,-1),(1,0,1),(-1,0,1),
              (-1,2,-1),(1,2,-1),(1,2,1),(-1,2,1)]
    loops = {'lower':[0,3,2,1], 'upper':[4,5,6,7]}
    geometry = dict(vertices=[dict(id=f'v{i}', position=list(point)) for i, point in enumerate(points)],
        faces=[dict(id=name, material='default', uv_island=f'i_{name}', corners=[
            dict(id=f'{name}_c{i}', vertex=f'v{index}', uv=uv) for i, (index,uv) in enumerate(
                zip(loop, ([0,0],[1,0],[1,1],[0,1])))]) for name,loop in loops.items()],
        uv_islands=[dict(id=f'i_{name}', faces=[name]) for name in loops])
    core = ModelingCore()
    source, _ = core.apply(core.new('bridge'), [dict(op='upgrade_schema', version=5),
        dict(op='add', id='tube', type='mesh', geometry=geometry)], 'bridge-source')
    request = [dict(op='mesh_bridge', id='tube', face_a='lower', face_b='upper')]
    bridged, _ = core.apply(source, request, 'bridge-boundaries')
    repeated, _ = core.apply(source, request, 'bridge-boundaries')
    result = bridged['elements'][0]['geometry']
    assert bridged == repeated and len(result['faces']) == 4
    assert core.diagnose(bridged)['valid']


def test_mesh_bridge_refuses_different_boundary_materials_without_changing_source():
    points = [(-1,0,-1),(1,0,-1),(1,0,1),(-1,0,1),
              (-1,2,-1),(1,2,-1),(1,2,1),(-1,2,1)]
    loops = {'lower':[0,3,2,1], 'upper':[4,5,6,7]}
    geometry = dict(vertices=[dict(id=f'v{i}', position=list(point)) for i, point in enumerate(points)],
        faces=[dict(id=name, material='other' if name == 'upper' else 'default',
                    uv_island=f'i_{name}', corners=[
            dict(id=f'{name}_c{i}', vertex=f'v{index}', uv=uv) for i, (index,uv) in enumerate(
                zip(loop, ([0,0],[1,0],[1,1],[0,1])))]) for name,loop in loops.items()],
        uv_islands=[dict(id=f'i_{name}', faces=[name]) for name in loops])
    core = ModelingCore()
    source, _ = core.apply(core.new('bridge-material-refusal'), [
        dict(op='material_add', material=dict(id='other', name='Other', color=[1,1,1,1],
            metallic=0, roughness=1)), dict(op='upgrade_schema', version=5),
        dict(op='add', id='tube', type='mesh', geometry=geometry)], 'bridge-material-source')
    before = deepcopy(source)
    with pytest.raises(AppError):
        core.apply(source, [dict(op='mesh_bridge', id='tube', face_a='lower', face_b='upper')],
                   'bridge-material-mismatch')
    assert source == before


def test_mesh_extrude_refuses_mixed_boundary_or_shared_uv_island_atomically():
    core = ModelingCore()
    source = core.new('extrude-refusal')
    points = [(0,0,0),(1,0,0),(2,0,0),(0,0,1),(1,0,1),(2,0,1)]
    geometry = dict(vertices=[dict(id=f'v{i}', position=list(point)) for i, point in enumerate(points)],
        faces=[dict(id='left', material='default', uv_island='li', corners=[
                    dict(id=f'l{i}', vertex=f'v{v}', uv=uv) for i, (v,uv) in enumerate(
                        [(0,[0,0]),(1,[1,0]),(4,[1,1]),(3,[0,1])])]),
               dict(id='right', material='default', uv_island='ri', corners=[
                    dict(id=f'r{i}', vertex=f'v{v}', uv=uv) for i, (v,uv) in enumerate(
                        [(1,[1,0]),(2,[2,0]),(5,[2,1]),(4,[1,1])])])],
        uv_islands=[dict(id='li', faces=['left']),dict(id='ri', faces=['right'])])
    source, _ = core.apply(source, [dict(op='upgrade_schema', version=5),
        dict(op='add', id='strip', type='mesh', geometry=geometry)], 'strip')
    before = deepcopy(source)
    with pytest.raises(AppError):
        core.apply(source, [dict(op='mesh_extrude', id='strip', face_id='left', distance=.2)], 'mixed')
    assert source == before

    shared = deepcopy(cube_geometry())
    x_plus = next(face for face in shared['faces'] if face['id'] == 'x_plus')
    x_plus['uv_island'] = 'island_z_plus'
    x_plus['corners'][1]['uv'] = [0,1]
    x_plus['corners'][2]['uv'] = [1,1]
    x_plus['corners'][0]['uv'] = [0,0]
    x_plus['corners'][3]['uv'] = [1,0]
    next(island for island in shared['uv_islands'] if island['id'] == 'island_z_plus')['faces'].append('x_plus')
    shared['uv_islands'] = [island for island in shared['uv_islands'] if island['id'] != 'island_x_plus']
    valid_shared, _ = core.apply(core.new('shared-island'), [dict(op='upgrade_schema', version=5),
        dict(op='add', id='cube', type='mesh', geometry=shared)], 'shared')
    unchanged = deepcopy(valid_shared)
    with pytest.raises(AppError):
        core.apply(valid_shared, [dict(op='mesh_extrude', id='cube', face_id='z_plus', distance=.2)], 'shared-face')
    assert valid_shared == unchanged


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
