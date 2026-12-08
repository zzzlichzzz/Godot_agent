"""Separate animation schema; each frame is an ordinary shared layered raster."""
import copy
from python.modules.graphics.shared.document import (identifier, text, integer, color,
    new_document as raster, validate as validate_raster, fail)

FIELDS = {'schema_version', 'kind', 'id', 'name', 'width', 'height', 'revision', 'loop', 'palette', 'frames'}


def new_document(id, name, width, height):
    integer(width, 1, 32, 'Frame width'); integer(height, 1, 32, 'Frame height')
    image = raster('frame_1', name, width, height)
    return dict(schema_version=1, kind='pixel_animation', id=identifier(id), name=text(name),
        width=width, height=height, revision=0, loop=True, palette=image['palette'],
        frames=[dict(id='frame_1', name='Frame 1', duration_ms=100, image=image)])


def validate(doc):
    if not isinstance(doc, dict) or set(doc) != FIELDS: fail('Unknown/missing animation fields')
    integer(doc['schema_version'], 1, 1, 'Animation schema')
    if doc['kind'] != 'pixel_animation': fail('Expected pixel_animation')
    identifier(doc['id']); text(doc['name']); integer(doc['revision'], 0, 2**53-1, 'Revision')
    integer(doc['width'], 1, 32, 'Frame width'); integer(doc['height'], 1, 32, 'Frame height')
    if type(doc['loop']) is not bool: fail('Animation loop must be boolean')
    palette = doc['palette']
    if not isinstance(palette, list) or not 1 <= len(palette) <= 32: fail('Use 1..32 palette entries')
    for rgba in palette: color(rgba)
    if not isinstance(doc['frames'], list) or not 1 <= len(doc['frames']) <= 16: fail('Use 1..16 frames')
    seen = set()
    for frame in doc['frames']:
        if not isinstance(frame, dict) or set(frame) != {'id', 'name', 'duration_ms', 'image'}:
            fail('Invalid frame fields')
        id = identifier(frame['id']); text(frame['name']); integer(frame['duration_ms'], 20, 2000, 'Frame duration ms')
        if id in seen: fail('Duplicate frame identity')
        seen.add(id); image = validate_raster(frame['image'])
        if (image['id'] != id or image['width'] != doc['width'] or image['height'] != doc['height']
                or image['palette'] != palette or any(v['kind'] != 'raster' for v in image['layers'])):
            fail('Frame raster identity/dimensions/palette mismatch or shader layer')
    return copy.deepcopy(doc)


def selected(doc, id):
    identifier(id)
    for frame in doc['frames']:
        if frame['id'] == id: return frame
    fail('Unknown frame; read timeline for IDs')
