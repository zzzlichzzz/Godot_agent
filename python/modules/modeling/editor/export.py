"""Validated local meshes and frames for the allowlisted native serializer."""
from hashlib import sha256
from .serialization import canonical
from .domain.document import validate
from .domain.mesh import primitive


def export_spec(document):
    document = validate(document)
    source = canonical(document)  # reject the source budget before mesh allocation
    children = {}
    for row in document['elements']:
        children.setdefault(row['parent'], []).append(row)
    elements = []

    def visit(parent):
        for row in sorted(children.get(parent, []), key=lambda e:(e['order'], e['id'])):
            elements.append(dict((k, row[k]) for k in (
                'id','type','name','parent','position','basis','pivot','material','visible','locked')))
            elements[-1]['mesh'] = None if row['type']=='group' else primitive(row)
            visit(row['id'])

    visit(None)
    return dict(schema_version=1, model_id=document['model_id'], name=document['name'],
                revision=document['revision'], source_sha256=sha256(source).hexdigest(),
                materials=document['materials'], elements=elements)
