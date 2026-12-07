"""Strict bounded model document. Input is always data, never instructions."""
import math
import re
from python.kernel.paths import normalize_rel

from python.kernel.errors import AppError
import python.modules.modeling.editor.domain.affine as a
from python.modules.modeling.shared.indexed_mesh import validate_geometry as validate_mesh_geometry
from python.modules.modeling.shared.animations import validate as validate_animations

MAX_ELEMENTS, MAX_TRIANGLES, MAX_BYTES = 1000, 100000, 8*1024*1024
MAX_OPS, MAX_MATERIALS, MAX_DEPTH = 256, 256, 64
ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z', re.ASCII)
ELEMENT_KEYS = {'id', 'type', 'name', 'parent', 'order', 'position', 'basis', 'pivot',
                'geometry', 'material', 'visible', 'locked'}
UV_FACES = ('left/-X', 'right/+X', 'bottom/-Y', 'top/+Y', 'front/-Z', 'back/+Z') + tuple(
    f'side/{i}' for i in range(128))


def fail(message, kind='invalid_input'):
    raise AppError(kind, message, hint='Read modeling schema v1; correct the indicated field and retry against the current revision.')


def keys(value, allowed, required=()):
    if not isinstance(value, dict) or set(value)-set(allowed) or set(required)-set(value):
        fail('Missing or unsupported fields.')


def ident(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        fail('ID must contain 1–64 ASCII letters, digits, underscores or hyphens.')
    return value


def integer(value, low=0, high=2**53-1):
    if type(value) is not int or not low <= value <= high:
        fail('Integer outside the supported range.')
    return value


def number(value, low=-1e6, high=1e6):
    if type(value) not in (int, float) or not low <= value <= high:
        fail('Number must be finite and within the supported range.')
    return float(value) + 0.0  # canonicalize negative zero


def vec(value, count=3):
    if not isinstance(value, list) or len(value) != count:
        fail('Invalid vector length.')
    return [number(v) for v in value]


def text(value):
    if not isinstance(value, str) or len(value) > 256 or any(ord(c) < 32 for c in value):
        fail('Name must be plain text, at most 256 characters without control characters.')
    try:
        value.encode('utf-8')
    except UnicodeError:
        fail('Name must be valid Unicode.')
    return value


def boolean(value):
    if type(value) is not bool:
        fail('Expected a boolean.')
    return value


def uv_faces(value):
    keys(value, UV_FACES)
    result = {}
    for face, rule in value.items():
        fields = {'rotation', 'flip_u', 'flip_v', 'tile_m'}
        keys(rule, fields, fields)
        rotation = integer(rule['rotation'], 0, 270)
        if rotation % 90: fail('UV rotation must be 0, 90, 180 or 270 degrees.')
        tile = vec(rule['tile_m'], 2)
        if min(tile) < .01: fail('UV tile size must be at least 0.01 metres.')
        result[face] = dict(rotation=rotation, flip_u=boolean(rule['flip_u']),
                            flip_v=boolean(rule['flip_v']), tile_m=tile)
    return result


def texture(value, version=2):
    if value is None: return None
    fields = {'path', 'source', 'filter', 'repeat'}
    if version >= 3: fields.add('uv_mode')
    if version >= 4: fields.add('uv_faces')
    keys(value, fields, fields)
    for key, suffix in [('path', '.png'), ('source', '.gagraphics.json')]:
        path = value[key]
        if key == 'source' and path is None: continue
        if (not isinstance(path, str) or len(path) > 240 or not path.startswith('res://')
                or not path.endswith(suffix) or normalize_rel(path[6:]) != path[6:]
                or any(ord(c) < 32 for c in path)):
            fail('Texture must reference a normalized project PNG/source, never a script or URL.')
    if value['filter'] not in ('nearest', 'linear'): fail('Unsupported texture filter.')
    result = dict(path=value['path'], source=value['source'], filter=value['filter'], repeat=boolean(value['repeat']))
    if version >= 3:
        if value['uv_mode'] not in ('legacy', 'meter_tile'): fail('Unsupported texture UV mode.')
        if value['uv_mode'] == 'meter_tile' and not result['repeat']:
            fail('Metre-tile UV mapping requires texture repeat to be enabled.')
        result['uv_mode'] = value['uv_mode']
    if version >= 4:
        result['uv_faces'] = uv_faces(value['uv_faces'])
        if result['uv_mode'] == 'legacy' and result['uv_faces']:
            fail('Legacy UV mapping cannot contain face adjustments; upgrade explicitly.')
    return result


def material(row, version=1):
    fields = {'id', 'name', 'color', 'metallic', 'roughness'}
    keys(row, fields | ({'texture'} if version >= 2 else set()), fields)
    color = vec(row['color'], 4)
    if any(not 0 <= v <= 1 for v in color):
        fail('Material color must be RGBA in [0,1].')
    result = dict(id=ident(row['id']), name=text(row['name']), color=color,
                  metallic=number(row['metallic'], 0, 1), roughness=number(row['roughness'], 0, 1))
    if version >= 2: result['texture'] = texture(row.get('texture'), version)
    return result


def geometry(kind, value, version=4, materials=()):
    if kind == 'group':
        keys(value, ())
        return {}
    if kind == 'box':
        keys(value, {'size'}, {'size'})
        size = vec(value['size'])
        if min(size) < 1e-5:
            fail('Box sizes must be at least 0.00001 metres.')
        return {'size':size}
    if kind == 'cylinder':
        keys(value, {'radius', 'height', 'segments'}, {'radius', 'height', 'segments'})
        return dict(radius=number(value['radius'], 1e-5), height=number(value['height'], 1e-5),
                    segments=integer(value['segments'], 3, 128))
    if kind == 'mesh' and version >= 5:
        try:
            return validate_mesh_geometry(value, set(materials))[0]
        except ValueError as error:
            fail(str(error))
    fail('Only box, cylinder and group elements are supported.')


def triangle_count(element):
    if element['type'] == 'mesh':
        return sum(len(face['corners'])-2 for face in element['geometry']['faces'])
    return {'group':0, 'box':12}.get(element['type'], 4*element['geometry'].get('segments', 0))


def validate(doc):
    fields = {'schema_version', 'model_id', 'revision', 'name', 'units', 'elements', 'materials'}
    if isinstance(doc, dict) and doc.get('schema_version') == 6: fields.add('animations')
    keys(doc, fields, fields)
    if type(doc['schema_version']) is not int or doc['schema_version'] not in (1, 2, 3, 4, 5, 6):
        fail('Unsupported model schema version; original source was not changed.')
    if doc['units'] != 'meters':
        fail('Model units must be meters.')
    if not isinstance(doc['elements'], list) or len(doc['elements']) > MAX_ELEMENTS:
        fail('Model element budget exceeded (1000).')
    if not isinstance(doc['materials'], list) or len(doc['materials']) > MAX_MATERIALS:
        fail('Model material budget exceeded (256).')
    materials = [material(row, doc['schema_version']) for row in doc['materials']]
    bindings = {m['id']:m.get('texture') for m in materials}
    mids = {m['id'] for m in materials}
    if len(mids) != len(materials):
        fail('Duplicate material ID.')
    elements = []
    for row in doc['elements']:
        keys(row, ELEMENT_KEYS, ELEMENT_KEYS)
        b = vec(row['basis'], 9)
        if abs(a.determinant(b)) < 1e-12:
            fail('Degenerate basis is unsupported; use a nonsingular transform.')
        kind = row['type']
        geom = geometry(kind, row['geometry'], doc['schema_version'], mids)
        mat = row['material']
        if (kind in ('group', 'mesh') and mat is not None) or (kind not in ('group', 'mesh') and
                (not isinstance(mat, str) or mat not in mids)):
            fail('Missing or invalid material reference.')
        elements.append(dict(id=ident(row['id']), type=kind, name=text(row['name']),
            parent=None if row['parent'] is None else ident(row['parent']), order=integer(row['order']),
            position=vec(row['position']), basis=b, pivot=vec(row['pivot']), geometry=geom,
            material=mat, visible=boolean(row['visible']), locked=boolean(row['locked'])))
    by_id = {e['id']:e for e in elements}
    if len(by_id) != len(elements):
        fail('Duplicate element ID.')
    if sum(triangle_count(e) for e in elements) > MAX_TRIANGLES:
        fail('Model triangle budget exceeded (100000).')
    # Bounded traversal catches cycles and missing/non-group parents without recursion.
    for row in elements:
        chain, current = set(), row
        while current is not None:
            if current['id'] in chain or len(chain) >= MAX_DEPTH:
                fail('Cyclic hierarchy or depth exceeds 64.')
            chain.add(current['id'])
            parent = current['parent']
            if parent is not None and (parent not in by_id or by_id[parent]['type'] != 'group'):
                fail('Parent must reference an existing group.')
            current = by_id.get(parent)
    animations = []
    if doc['schema_version'] == 6:
        try:
            animations = validate_animations(doc['animations'], elements)
        except (ValueError, TypeError, KeyError) as error:
            fail(str(error))
    clean = dict(schema_version=doc['schema_version'], model_id=ident(doc['model_id']), revision=integer(doc['revision']),
                 name=text(doc['name']), units='meters',
                 elements=sorted(elements, key=lambda e:(e['parent'] or '', e['order'], e['id'])),
                 materials=sorted(materials, key=lambda m:m['id']))
    if doc['schema_version'] == 6: clean['animations'] = animations
    # Bounds on *composed* transforms prevent nested finite bases overflowing downstream.
    worlds = {}
    def world(e):
        if e['id'] not in worlds:
            p = by_id.get(e['parent'])
            w = a.compose(world(p), a.local(e)) if p else a.local(e)
            if any(not math.isfinite(v) or abs(v) > 1e6 for v in w[0]+w[1]):
                fail('Composed transform exceeds the finite coordinate budget.')
            if abs(a.determinant(w[0])) < 1e-12:
                fail('Composed transform is degenerate.')
            worlds[e['id']] = w
        return worlds[e['id']]
    for e in elements:
        w = world(e)
        g = e['geometry']
        if e['type'] == 'box':
            points = ([x*g['size'][0]/2, y*g['size'][1]/2, z*g['size'][2]/2]
                      for x in (-1,1) for y in (-1,1) for z in (-1,1))
        elif e['type'] == 'cylinder':
            points = ([g['radius']*math.cos(2*math.pi*i/g['segments']), y*g['height']/2,
                       g['radius']*math.sin(2*math.pi*i/g['segments'])]
                      for y in (-1,1) for i in range(g['segments']))
        elif e['type'] == 'mesh':
            points = (row['position'] for row in g['vertices'])
        else:
            points = ()
        if any(not math.isfinite(v) or abs(v) > 1e6 for p in points for v in a.point(w, p)):
            fail('Transformed geometry exceeds the finite coordinate budget.')
        binding = bindings.get(e['material'])
        if binding and binding.get('uv_faces'):
            from .mesh import primitive
            primitive(e, w, binding)  # Same derived UV budget for load, edits and export.
    return clean


def new_document(model_id, name='Model'):
    return validate(dict(schema_version=1, model_id=model_id, revision=0, name=name, units='meters',
        elements=[], materials=[dict(id='default', name='Default', color=[.65, .65, .7, 1],
                                     metallic=0, roughness=.8)]))
