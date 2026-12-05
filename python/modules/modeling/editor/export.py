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
    exported_materials = []
    for material in document['materials']:
        exported = dict(material)
        binding = exported.get('texture')
        if isinstance(binding, dict):
            exported['texture'] = {key:value for key,value in binding.items() if key != 'uv_mode'}
        exported_materials.append(exported)
    for row in document['elements']:
        children.setdefault(row['parent'], []).append(row)
    elements = []

    def visit(parent):
        for row in sorted(children.get(parent, []), key=lambda e:(e['order'], e['id'])):
            elements.append(dict((k, row[k]) for k in (
                'id','type','name','parent','position','basis','pivot','material','visible','locked')))
            binding = materials[row['material']].get('texture') if row['material'] else None
            uv_mode = binding.get('uv_mode', 'legacy') if isinstance(binding, dict) else 'legacy'
            elements[-1]['mesh'] = None if row['type']=='group' else primitive(row, worlds[row['id']], uv_mode)
            visit(row['id'])

    visit(None)
    return dict(schema_version=1, model_id=document['model_id'], name=document['name'],
                revision=document['revision'], source_sha256=sha256(source).hexdigest(),
                materials=exported_materials, elements=elements)
