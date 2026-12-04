"""The exact selected-document context; no file access or inherited file authority."""
from hashlib import sha256
from .serialization import canonical


def context(document, identity):
    return dict(identity=identity, revision=document['revision'], width=document['width'], height=document['height'],
        name=document['name'], source_sha256=sha256(canonical(document)).hexdigest(),
        layers=[dict(id=l['id'], name=l['name'], kind=l['kind']) for l in document['layers']],
        includes='Selected artwork pixels, palette and layer names; no other project files.')
