"""Addressed bounded PNG and lossless indexed text feedback, not aesthetic scoring."""
from base64 import b64encode
from python.formats.png import encode
from .domain.document import integer
from .domain.raster import composite
from .domain.workflow import inspect_stage, mask, fail


def preview(workflow, query):
    required = {'x', 'y', 'width', 'height'}
    if not isinstance(query, dict) or not required <= set(query) or set(query)-required-{'view', 'scale', 'background'}:
        fail('Preview requires x,y,width,height; optional view, integer scale and background.')
    if query.get('view', 'tile') not in ('tile', 'canvas'): fail('Preview view is tile or canvas.')
    if query.get('background', 'transparent') not in ('transparent', 'checkerboard'):
        fail('Preview background is transparent or checkerboard.')
    scale = query.get('scale', 1); integer(scale, 1, 8, 'scale')
    doc = workflow['document']; x, y, w, h = (query[k] for k in ('x', 'y', 'width', 'height'))
    integer(x, 0, doc['width']-1, 'x'); integer(y, 0, doc['height']-1, 'y')
    integer(w, 1, min(32, doc['width']-x), 'width'); integer(h, 1, min(32, doc['height']-y), 'height')
    raw = composite(doc); rgba = bytearray(); palette = []; rows = []; masks = []; silhouette = mask(workflow)
    positions = []
    for yy in range(y, y+h):
        row = []; bits = ''
        for xx in range(x, x+w):
            at = yy*doc['width']+xx; color = list(raw[at*4:at*4+4]); rgba.extend(color); positions.append(at)
            if color not in palette: palette.append(color)
            row.append(palette.index(color)); bits += '1' if at in silhouette else '0'
        rows.append(row); masks.append(bits)
    reply = dict(inspect_stage(workflow), tile={key: query[key] for key in ('x','y','width','height')},
        palette=palette, indices=rows, mask=masks, mimeType='image/png')
    image_x, image_y, image_w, image_h, image_raw = x, y, w, h, bytes(rgba)
    if query.get('view') == 'canvas':
        image_x, image_y, image_w, image_h, image_raw = 0, 0, doc['width'], doc['height'], raw
    if image_w*scale > 256 or image_h*scale > 256: fail('Scaled preview edge exceeds 256 pixels.')
    if query.get('view') == 'canvas' or scale != 1:
        reply['image_rect'] = dict(x=image_x, y=image_y, width=image_w, height=image_h)
    if query.get('background') == 'checkerboard':
        shown = bytearray()
        for yy in range(image_h):
            for xx in range(image_w):
                at = (yy*image_w+xx)*4; color = image_raw[at:at+4]
                gray = 232 if ((image_x+xx)//4+(image_y+yy)//4) % 2 == 0 else 208
                shown.extend((channel*color[3]+gray*(255-color[3])+127)//255 for channel in color[:3])
                shown.append(255)
        image_raw = bytes(shown)
        reply['image_background'] = 'checkerboard'
    if scale != 1:
        reply['image_scale'] = scale
        enlarged = bytearray()
        for yy in range(image_h):
            row = b''.join(image_raw[(yy*image_w+xx)*4:(yy*image_w+xx)*4+4]*scale for xx in range(image_w))
            enlarged.extend(row*scale)
        image_raw = bytes(enlarged)
    reply['png_b64'] = b64encode(encode(image_w*scale,image_h*scale,image_raw)).decode('ascii')
    return reply, positions
