"""An exact selected animation context, never a project/code attachment."""
from hashlib import sha256
from copy import deepcopy
from .serialization import canonical


def context(document, identity):
    return dict(identity=deepcopy(identity), kind=document.get('kind', 'pixel_animation'), revision=document['revision'], width=document['width'], height=document['height'],
        name=document['name'], loop=document['loop'], source_sha256=sha256(canonical(document)).hexdigest(),
        frames=[dict(id=v['id'], name=v['name'], duration_ms=v['duration_ms']) for v in document['frames']])
