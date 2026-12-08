"""Exact frame/contact-sheet PNGs; onion presentation never credits frame inspection."""
import math
from hashlib import sha256
from python.formats import png
from python.modules.graphics.shared.document import integer, packed
from python.modules.graphics.shared.raster import composite, put
from .domain.document import selected
from .commands import fail


def timeline(doc):
    return dict(revision=doc['revision'], width=doc['width'], height=doc['height'], loop=doc['loop'],
        palette=doc['palette'], duration_ms=sum(v['duration_ms'] for v in doc['frames']),
        frames=[dict(id=v['id'], name=v['name'], duration_ms=v['duration_ms'],
            layers=[{k: row[k] for k in ('id', 'name', 'visible', 'opacity')} for row in v['image']['layers']],
            rgba_sha256=sha256(composite(v['image'])).hexdigest()) for v in doc['frames']])


def sheet(doc):
    n = len(doc['frames']); columns = min(4, n); rows = math.ceil(n/columns)
    w, h = doc['width'], doc['height']; output = bytearray(columns*w*rows*h*4)
    for index, frame in enumerate(doc['frames']):
        raw = composite(frame['image']); x, y = index % columns*w, index//columns*h
        for yy in range(h):
            at = ((y+yy)*columns*w+x)*4
            output[at:at+w*4] = raw[yy*w*4:(yy+1)*w*4]
    return columns*w, rows*h, bytes(output), columns


def preview(doc, query):
    if not isinstance(query, dict) or query.get('view') not in ('frame', 'sheet', 'onion'):
        fail('Preview view must be frame, sheet or onion')
    view = query['view']; required = {'view', 'scale'} | ({'frame'} if view != 'sheet' else set())
    if set(query) not in (required, required | {'background'}): fail('Unknown/missing preview query fields')
    scale = integer(query['scale'], 1, 8, 'Integer nearest scale')
    background = query.get('background', 'transparent')
    if background not in ('transparent', 'checkerboard'): fail('Unknown preview background')
    covered = []; result = dict(timeline(doc), view=view, image_scale=scale, image_background=background)
    if view == 'sheet':
        w, h, raw, columns = sheet(doc); covered = [v['id'] for v in doc['frames']]
        result['cells'] = [dict(frame=v['id'], rect=[i % columns*doc['width'], i//columns*doc['height'],
            doc['width'], doc['height']]) for i, v in enumerate(doc['frames'])]
    else:
        frame = selected(doc, query['frame']); w, h = doc['width'], doc['height']; raw = composite(frame['image'])
        colors = []; indices = []
        for at in range(0, len(raw), 4):
            rgba = list(raw[at:at+4])
            if rgba not in colors: colors.append(rgba)
            indices.append(colors.index(rgba))
        result.update(frame=frame['id'], rgba_sha256=sha256(raw).hexdigest(), palette=colors,
            indices=[indices[y*w:(y+1)*w] for y in range(h)])
        if view == 'frame': covered = [frame['id']]
        else:
            idx = doc['frames'].index(frame); output = bytearray(w*h*4)
            neighbors = [(idx-1, (255, 80, 80)), (idx+1, (80, 180, 255))]
            for other, tint in neighbors:
                if not 0 <= other < len(doc['frames']):
                    if not doc['loop']: continue
                    other %= len(doc['frames'])
                ghost = composite(doc['frames'][other]['image'])
                for at in range(0, len(ghost), 4):
                    if ghost[at+3]: output[at:at+4] = bytes((*tint, 90))
            for at in range(0, len(raw), 4):
                if raw[at+3]: output[at:at+4] = raw[at:at+4]
            raw = bytes(output); result['presentation_only'] = True
    if w*scale > 256 or h*scale > 256: fail('Preview PNG edge exceeds 256; choose a smaller scale')
    if background == 'checkerboard':
        shown = bytearray(raw)
        for y in range(h):
            for x in range(w):
                at = (y*w+x)*4; alpha = raw[at+3]; tone = 72 if (x//4+y//4) % 2 else 104
                shown[at:at+4] = bytes([(raw[at+c]*alpha+tone*(255-alpha)+127)//255 for c in range(3)]+[255])
        raw = bytes(shown)
    enlarged = b''.join(b''.join(raw[(y*w+x)*4:(y*w+x+1)*4]*scale for x in range(w))*scale for y in range(h))
    result.update(png_b64=packed(png.encode(w*scale, h*scale, enlarged)), image_width=w*scale, image_height=h*scale,
        inspected_frames=covered)
    return result, covered
