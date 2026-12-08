"""Version-one editable pixel sources. Detached data only; never project paths or IO."""
import base64
import binascii
import copy
import re
from python.kernel.errors import AppError

MAX_SOURCE = 8 * 1024 * 1024
FIELDS = {'schema_version', 'id', 'name', 'width', 'height', 'revision', 'palette', 'layers'}
LAYER_FIELDS = {'id', 'name', 'kind', 'visible', 'opacity', 'pixels', 'generator'}


def fail(message):
    raise AppError('invalid_input', message)


def integer(value, low, high, name='Number'):
    if type(value) is not int or not low <= value <= high:
        fail(f'{name} must be an integer in {low}..{high}')
    return value


def text(value, limit=160):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or '\x00' in value:
        fail('Invalid or oversized text')
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value):
        fail('Invalid graphics identity')
    return value


def color(value):
    if not isinstance(value, list) or len(value) != 4: fail('Expected RGBA8 color')
    for v in value: integer(v, 0, 255, 'Color channel')
    return value


def decode_pixels(value, width, height):
    expected = width*height*4
    if not isinstance(value, str) or len(value) != ((expected+2)//3)*4:
        fail('Invalid RGBA8 payload size')
    try: raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc: raise AppError('invalid_input', 'Invalid pixel base64') from exc
    if len(raw) != expected or base64.b64encode(raw).decode('ascii') != value:
        fail('Non-canonical RGBA8 payload')
    return raw


def packed(raw):
    return base64.b64encode(raw).decode('ascii')


def layer(layer_id, name, width, height):
    return dict(id=identifier(layer_id), name=text(name), kind='raster', visible=True,
                opacity=255, pixels=packed(bytes(width*height*4)), generator=None)


def new_document(document_id, name, width, height):
    integer(width, 1, 256, 'Width'); integer(height, 1, 256, 'Height')
    return dict(schema_version=1, id=identifier(document_id), name=text(name), width=width,
                height=height, revision=0, palette=[[0, 0, 0, 255], [255, 255, 255, 255]],
                layers=[layer('layer_1', 'Слой 1', width, height)])


def validate(doc):
    if not isinstance(doc, dict) or set(doc) != FIELDS: fail('Unknown or missing graphics source fields')
    integer(doc['schema_version'], 1, 1, 'Source version')
    identifier(doc['id']); text(doc['name'])
    width = integer(doc['width'], 1, 256, 'Width')
    height = integer(doc['height'], 1, 256, 'Height')
    integer(doc['revision'], 0, 2**53-1, 'Revision')
    if not isinstance(doc['palette'], list) or not 1 <= len(doc['palette']) <= 256: fail('Invalid palette')
    for item in doc['palette']: color(item)
    layers = doc['layers']
    if not isinstance(layers, list) or not 1 <= len(layers) <= 16: fail('Expected 1..16 layers')
    seen = set()
    for item in layers:
        if not isinstance(item, dict) or set(item) != LAYER_FIELDS: fail('Invalid layer fields')
        identifier(item['id']); text(item['name'])
        if item['id'] in seen: fail('Duplicate layer identity')
        seen.add(item['id'])
        if type(item['visible']) is not bool: fail('Layer visibility must be boolean')
        integer(item['opacity'], 0, 255, 'Layer opacity')
        decode_pixels(item['pixels'], width, height)
        if item['kind'] == 'raster':
            if item['generator'] is not None: fail('Raster layer cannot carry a generator')
        elif item['kind'] == 'shader':
            from .generators import validate_generator
            validate_generator(item['generator'])
        else: fail('Unknown layer kind')
    return copy.deepcopy(doc)
