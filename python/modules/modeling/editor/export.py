"""Validated local meshes and frames for the allowlisted native serializer."""
from hashlib import sha256
from .serialization import canonical
from .domain.document import validate
from .domain.mesh import primitive
from .domain.query import world_matrices


def export_spec(document):
    document = validate(document)
    source = canonical(document)  # reject the source budget before mesh allocation
    children = {}
    worlds = world_matrices(document)
    materials = {row['id']:row for row in document['materials']}
    version = (5 if document['schema_version'] == 6 else
               3 if any(row['type'] == 'mesh' for row in document['elements']) else 1)
    exported_materials = []
    for material in document['materials']:
        exported = dict(material)
        binding = exported.get('texture')
        if isinstance(binding, dict):
            exported['texture'] = {key:binding[key] for key in ('path','source','filter','repeat')}
        exported_materials.append(exported)
    for row in document['elements']:
        children.setdefault(row['parent'], []).append(row)
    elements = []

    def visit(parent):
        for row in sorted(children.get(parent, []), key=lambda e:(e['order'], e['id'])):
            elements.append(dict((k, row[k]) for k in (
                'id','type','name','parent','position','basis','pivot','material','visible','locked')))
            binding = materials[row['material']].get('texture') if row['material'] else None
            if row['type'] == 'mesh':
                rendered = primitive(row)
                elements[-1]['type'] = 'editable_mesh'
                elements[-1]['mesh'] = dict(front_face='clockwise', surfaces=[dict(front_face='clockwise',
                    material=surface['material'], vertices=surface['vertices'], normals=surface['normals'],
                    indices=surface['indices'], uvs=surface['uvs']) for surface in rendered['surfaces']])
            else:
                elements[-1]['mesh'] = None if row['type']=='group' else primitive(row, worlds[row['id']], binding)
            visit(row['id'])

    visit(None)
    result = dict(schema_version=version, model_id=document['model_id'], name=document['name'],
                  revision=document['revision'], source_sha256=sha256(source).hexdigest(),
                  materials=exported_materials, elements=elements)
    if version == 5: result['animations'] = document['animations']
    return result
