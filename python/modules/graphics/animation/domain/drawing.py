"""Small exact frame helpers; no reference loading, sampling or external IO."""
from python.modules.graphics.shared.document import color, decode_pixels, packed, integer, fail
from python.modules.graphics.shared.raster import point, rectangle, line, put
from python.modules.graphics.shared.operations import apply_batch, selected

FIELDS = {'polygon': {'layer', 'points', 'color'}, 'runs': {'layer', 'runs', 'color'},
    'patch': {'layer', 'rect', 'rows'}, 'shift': {'layer', 'rect', 'dx', 'dy'}}
FORBIDDEN = {'resize', 'crop', 'palette_set', 'document_set', 'shader_add', 'shader_set', 'rasterize'}


def edit(image, operation):
    kind = operation.get('op') if isinstance(operation, dict) else None
    if not isinstance(kind, str) or kind in FORBIDDEN: fail('Unknown/forbidden frame drawing operation')
    if kind not in FIELDS: return apply_batch(image, [operation])
    if set(operation) != FIELDS[kind] | {'op'}: fail('Unknown/missing frame drawing fields')
    item = selected(image, operation['layer']); w, h = image['width'], image['height']
    raw = bytearray(decode_pixels(item['pixels'], w, h))
    if kind == 'polygon':
        points = operation['points']
        if not isinstance(points, list) or not 3 <= len(points) <= 64: fail('Use 3..64 polygon vertices')
        points = [point(v, w, h) for v in points]; rgba = bytes(color(operation['color']))
        edges = list(zip(points, points[1:]+points[:1]))
        for y in range(h):
            for x in range(w):
                inside = False
                for (ax, ay), (bx, by) in edges:
                    if (2*ay > 2*y+1) != (2*by > 2*y+1):
                        cross = (2*x+1-2*ax)*(by-ay) - (2*y+1-2*ay)*(bx-ax)
                        if (cross < 0) == (by > ay): inside = not inside
                if inside: put(raw, w, h, x, y, rgba)
        for a, b in edges:
            for x, y in line(a, b): put(raw, w, h, x, y, rgba)
    elif kind == 'runs':
        runs = operation['runs']; rgba = bytes(color(operation['color']))
        if not isinstance(runs, list) or not 1 <= len(runs) <= 1024: fail('Use 1..1024 inclusive [y,x0,x1] runs')
        for run in runs:
            if not isinstance(run, list) or len(run) != 3: fail('Expected [y,x0,x1]')
            y = integer(run[0], 0, h-1); x0 = integer(run[1], 0, w-1); x1 = integer(run[2], x0, w-1)
            raw[(y*w+x0)*4:(y*w+x1+1)*4] = rgba*(x1-x0+1)
    elif kind == 'patch':
        x, y, ww, hh = rectangle(operation['rect'], w, h); rows = operation['rows']
        if not isinstance(rows, list) or len(rows) != hh: fail('Patch rows must match rect height')
        for yy, row in enumerate(rows):
            if not isinstance(row, list) or len(row) != ww: fail('Patch columns must match rect width')
            for xx, index in enumerate(row):
                integer(index, 0, len(image['palette'])-1, 'Palette index')
                put(raw, w, h, x+xx, y+yy, bytes(image['palette'][index]))
    else:
        x, y, ww, hh = rectangle(operation['rect'], w, h)
        dx = integer(operation['dx'], -w+1, w-1); dy = integer(operation['dy'], -h+1, h-1)
        if not (0 <= x+dx <= w-ww and 0 <= y+dy <= h-hh): fail('Shift would clip; no pixels changed')
        source = {(y+yy)*w+x+xx for yy in range(hh) for xx in range(ww)}
        targets = {p: (p//w+dy)*w+p%w+dx for p in source}
        if any(raw[p*4+3] for p in set(targets.values())-source): fail('Shift destination occupied outside selection')
        before = bytes(raw)
        for p in source: raw[p*4:p*4+4] = bytes(4)
        for src, dst in targets.items(): raw[dst*4:dst*4+4] = before[src*4:src*4+4]
    item['pixels'] = packed(raw)
    return image
