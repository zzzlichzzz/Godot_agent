"""Addressed bounded PNG and lossless indexed text feedback, not aesthetic scoring."""
from base64 import b64encode
from python.formats.png import encode
from .domain.document import integer
from .domain.raster import composite
from .domain.workflow import inspect_stage, mask, fail


def preview(workflow, query):
    if not isinstance(query, dict) or set(query) != {'x', 'y', 'width', 'height'}: fail('Preview requires x,y,width,height.')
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
    return dict(inspect_stage(workflow), tile=query, palette=palette, indices=rows, mask=masks,
        mimeType='image/png', png_b64=b64encode(encode(w,h,bytes(rgba))).decode('ascii')), positions
