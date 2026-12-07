"""Static sibling selection and material batching; no transforms or project IO."""
from collections import defaultdict
from hashlib import sha256
import math
from python.kernel.errors import AppError

IDENTITY = [1,0,0,0,1,0,0,0,1]


def fail(message):
    raise AppError('invalid_input', message)


def _eligible(document):
    groups = {row['id']:[] for row in document['elements'] if row['type']=='group'}
    materials = {row['id']:row for row in document['materials']}
    animated = {track['element_id'] for clip in document.get('animations', [])
                for track in clip['tracks']}
    for row in document['elements']:
        if row['type'] == 'mesh':
            material_ids = {face['material'] for face in row['geometry']['faces']}
            opaque = bool(material_ids) and all(materials[id_]['color'][3] == 1 for id_ in material_ids)
        else:
            opaque = row['type'] != 'group' and materials[row['material']]['color'][3] == 1
        if opaque and row['parent'] in groups and row['visible'] and row['id'] not in animated:
            groups[row['parent']].append(row)
    return groups


def choices(document):
    eligible = _eligible(document)
    names = {row['id']:row.get('name',row['id']) for row in document['elements']}
    return [dict(id=id_,name=names[id_],eligible_parts=len(members),eligible=len(members)>=2,
        reason='' if len(members)>=2 else 'Нужно минимум две прямые видимые непрозрачные детали.')
        for id_,members in sorted(eligible.items())]


def selection(document, ids):
    if (not isinstance(ids, list) or len(ids)>100 or
            any(not isinstance(id_,str) for id_ in ids) or len(set(ids))!=len(ids)):
        fail('Select at most 100 distinct static group IDs.')
    elements = {row['id']:row for row in document['elements']}
    eligible = _eligible(document)
    groups = {}
    for id_ in sorted(ids):
        if id_ not in elements or elements[id_]['type']!='group':
            fail('Every static export ID must address an existing group.')
        members = eligible[id_]
        if len(members)<2:
            fail(f'Группа {id_}: нужно минимум две прямые видимые непрозрачные детали; сейчас {len(members)}. Вложенные группы, скрытые и прозрачные детали не объединяются.')
        groups[id_] = members
    return groups


def _surface(material, rows):
    result = dict(material=material, vertices=[], normals=[], uvs=[], indices=[], front_face='clockwise')
    for row in rows:
        # Preserve existing serializer numeric bounds instead of silently expanding
        # them when an inverse tiny parent frame produces huge local coordinates.
        if any(not math.isfinite(v) or abs(v)>1_000_000
               for point in row['vertices']+row['normals'] for v in point):
            fail('Compiled group-local coordinates exceed the existing serializer budget.')
        offset = len(result['vertices'])
        for key in ('vertices','normals','uvs'):
            result[key].extend([value[:] for value in row[key]])
        result['indices'].extend(value+offset for value in row['indices'])
    return result


def assemble(spec, groups, meshes):
    removed = {row['id'] for members in groups.values() for row in members}
    used = {row['id'] for row in spec['elements']}
    merged = {}
    for id_, members in groups.items():
        suffix = 0
        while True:
            output_id = 'static_'+sha256((id_+':'+str(suffix)).encode()).hexdigest()[:32]
            if output_id not in used: break
            suffix += 1
        used.add(output_id)
        by_material = defaultdict(list)
        for row in meshes[id_]:
            for surface in row.get('surfaces', [row]):
                by_material[surface['material']].append(surface)
        merged[id_] = dict(id=output_id, type='mesh', name='Static '+id_, parent=id_,
            position=[0,0,0], basis=IDENTITY[:], pivot=[0,0,0], material=None,
            visible=True, locked=all(row['locked'] for row in members),
            source_ids=[row['id'] for row in members],
            mesh=dict(surfaces=[_surface(mat,rows) for mat,rows in sorted(by_material.items())]))
    elements = []
    for row in spec['elements']:
        if row['id'] not in removed: elements.append(row)
        if row['id'] in merged: elements.append(merged[row['id']])
    # Each inserted mesh replaces >=2 leaves, so element/triangle budgets cannot grow.
    count = sum(row['type']!='group' for row in spec['elements'])
    version = (5 if spec['schema_version'] == 5 else
               4 if any(row['type'] == 'editable_mesh' for row in spec['elements']) else 2)
    return dict(spec, schema_version=version, elements=elements, optimization=dict(
        static_groups=sorted(groups), source_meshes=count,
        output_meshes=sum(row['type']!='group' for row in elements)))
