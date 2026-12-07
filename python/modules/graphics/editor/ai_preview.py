"""Addressed bounded PNG and lossless indexed text feedback, not aesthetic scoring."""
from base64 import b64encode
from python.formats.png import encode
from .domain.document import integer
from .domain.raster import composite
from .domain.workflow import inspect_stage, mask, fail
from .domain.comparison import compare


def present(raw, x, y, width, height, background):
    if background != 'checkerboard': return raw
    shown = bytearray()
    for yy in range(height):
        for xx in range(width):
            at = (yy*width+xx)*4; color = raw[at:at+4]
            gray = 232 if ((x+xx)//4+(y+yy)//4) % 2 == 0 else 208
            shown.extend((channel*color[3]+gray*(255-color[3])+127)//255 for channel in color[:3])
            shown.append(255)
    return bytes(shown)


def board(workflow, base, revision, rect, after, background, scale):
    report, before, visual, region = compare(workflow, base, revision)
    x, y, width, height = rect; canvas_width = workflow['document']['width']
    selected = [yy*canvas_width+xx for yy in range(y, y+height) for xx in range(x, x+width)]
    panels = [b''.join(before[at*4:at*4+4] for at in selected), after]
    for area, color in ((visual, bytes([255, 0, 255, 255])), (region, bytes([0, 255, 255, 255]))):
        panels.append(b''.join(color if at in area else bytes(4) for at in selected))
    panels = [present(raw, x, y, width, height, background) for raw in panels]
    output = bytearray()
    for left, right in ((0, 1), (2, 3)):
        for yy in range(height):
            for index in (left, right): output.extend(panels[index][yy*width*4:(yy+1)*width*4])
    report.update(shown_visual_changed_pixels=len(visual & set(selected)), shown_region_changed_pixels=len(region & set(selected)),
        panels={name: dict(x=(index % 2)*width*scale, y=(index//2)*height*scale, width=width*scale, height=height*scale)
                for index, name in enumerate(('before', 'after', 'rgba_changes', 'ownership_changes'))},
        rgba_change_color=[255, 0, 255, 255], ownership_change_color=[0, 255, 255, 255])
    return bytes(output), report


def preview(workflow, query, *, comparison_base=None):
    required = {'x', 'y', 'width', 'height'}
    if not isinstance(query, dict) or not required <= set(query) or set(query)-required-{'view', 'scale', 'background', 'compare_to_revision'}:
        fail('Preview requires x,y,width,height; optional view, integer scale, background and compare_to_revision.')
    comparing = 'compare_to_revision' in query
    if comparing: integer(query['compare_to_revision'], 0, 2**53-1, 'compare_to_revision')
    if query.get('view', 'tile') not in ('tile', 'canvas'): fail('Preview view is tile or canvas.')
    if query.get('background', 'transparent') not in ('transparent', 'checkerboard'):
        fail('Preview background is transparent or checkerboard.')
    scale = query.get('scale', 1); integer(scale, 1, 8, 'scale')
    doc = workflow['document']; x, y, w, h = (query[k] for k in ('x', 'y', 'width', 'height'))
    integer(x, 0, doc['width']-1, 'x'); integer(y, 0, doc['height']-1, 'y')
    limit = 64 if doc['width'] > 64 else 32
    integer(w, 1, min(limit, doc['width']-x), 'width'); integer(h, 1, min(limit, doc['height']-y), 'height')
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
    edge = 2 if comparing else 1
    if image_w*scale*edge > 256 or image_h*scale*edge > 256: fail('Scaled preview edge exceeds 256 pixels.')
    if query.get('view') == 'canvas' or scale != 1 or comparing:
        reply['image_rect'] = dict(x=image_x, y=image_y, width=image_w, height=image_h)
    background = query.get('background', 'transparent')
    if comparing:
        image_raw, report = board(workflow, comparison_base, query['compare_to_revision'],
            (image_x, image_y, image_w, image_h), image_raw, background, scale)
        reply.update(comparison=report, image_layout='comparison_2x2')
        image_w *= 2; image_h *= 2
    else:
        image_raw = present(image_raw, image_x, image_y, image_w, image_h, background)
    if background == 'checkerboard': reply['image_background'] = background
    if scale != 1:
        reply['image_scale'] = scale
        enlarged = bytearray()
        for yy in range(image_h):
            row = b''.join(image_raw[(yy*image_w+xx)*4:(yy*image_w+xx)*4+4]*scale for xx in range(image_w))
            enlarged.extend(row*scale)
        image_raw = bytes(enlarged)
    reply['png_b64'] = b64encode(encode(image_w*scale,image_h*scale,image_raw)).decode('ascii')
    return reply, positions
