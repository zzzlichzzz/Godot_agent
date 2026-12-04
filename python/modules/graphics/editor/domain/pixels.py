"""Raster operations; every coordinate is validated before bounded pixel work."""
from .document import color, decode_pixels, fail, integer, packed
from .raster import crop, flood, line, point, put, rectangle

FIELDS = {
    'paint': {'layer', 'points', 'color', 'size'},
    'fill': {'layer', 'at', 'color'},
    'rectangle': {'layer', 'rect', 'color', 'filled'},
    'ellipse': {'layer', 'rect', 'color', 'filled'},
    'clear': {'layer', 'rect'}, 'flip': {'layer', 'rect', 'axis'},
    'paste': {'layer', 'at', 'width', 'height', 'pixels'},
}


def stroke(op, width, height):
    points = op['points']
    if not isinstance(points, list) or not 1 <= len(points) <= 65536: fail('Invalid stroke points')
    points = [point(p, width, height) for p in points]
    size = integer(op['size'], 1, 16, 'Brush size')
    work = size*size*(1+sum(max(abs(b[0]-a[0]), abs(b[1]-a[1]))+1
                          for a, b in zip(points, points[1:])))
    if work > 2*1024*1024: fail('Stroke exceeds pixel work budget')
    return points, size, work


def _shape(raw, width, height, op):
    x, y, w, h = rectangle(op['rect'], width, height)
    rgba = bytes(color(op['color']))
    if type(op['filled']) is not bool: fail('Shape fill must be boolean')

    def inside(xx, yy):
        return 0 <= xx < w and 0 <= yy < h and ((2*xx+1-w)*h)**2+((2*yy+1-h)*w)**2 <= (w*h)**2

    for yy in range(h):
        for xx in range(w):
            draw = op['filled'] or xx in (0, w-1) or yy in (0, h-1)
            if op['op'] == 'ellipse':
                draw = inside(xx, yy) and (op['filled'] or any(not inside(xx+dx, yy+dy)
                       for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))))
            if draw: put(raw, width, height, x+xx, y+yy, rgba)


def edit(item, op, width, height):
    if item['kind'] != 'raster': fail('Rasterize the shader layer before painting')
    raw = bytearray(decode_pixels(item['pixels'], width, height))
    kind = op['op']
    if kind == 'paint':
        points, size, _ = stroke(op, width, height)
        rgba = bytes(color(op['color']))
        put(raw, width, height, *points[0], rgba, size)
        for a, b in zip(points, points[1:]):
            for x, y in line(a, b): put(raw, width, height, x, y, rgba, size)
    elif kind == 'fill':
        flood(raw, width, height, point(op['at'], width, height), bytes(color(op['color'])))
    elif kind in ('rectangle', 'ellipse'):
        _shape(raw, width, height, op)
    elif kind == 'clear':
        x, y, w, h = rectangle(op['rect'], width, height)
        for yy in range(y, y+h): raw[(yy*width+x)*4:(yy*width+x+w)*4] = bytes(w*4)
    elif kind == 'flip':
        rect = rectangle(op['rect'], width, height)
        x, y, w, h = rect
        source = crop(raw, width, rect)
        if op['axis'] not in ('x', 'y'): fail('Flip axis must be x or y')
        for yy in range(h):
            for xx in range(w):
                sx, sy = (w-1-xx if op['axis'] == 'x' else xx), (h-1-yy if op['axis'] == 'y' else yy)
                put(raw, width, height, x+xx, y+yy, source[(sy*w+sx)*4:(sy*w+sx)*4+4])
    elif kind == 'paste':
        x, y = point(op['at'], width, height)
        w, h = integer(op['width'], 1, 256), integer(op['height'], 1, 256)
        source = decode_pixels(op['pixels'], w, h)
        if x+w > width or y+h > height: fail('Clipboard does not fit the canvas')
        for yy in range(h): raw[((y+yy)*width+x)*4:((y+yy)*width+x+w)*4] = source[yy*w*4:(yy+1)*w*4]
    item['pixels'] = packed(bytes(raw))


def resize(doc, op):
    width, height = doc['width'], doc['height']
    if op['op'] == 'crop':
        rect = rectangle(op['rect'], width, height)
        new_width, new_height = rect[2:]
    else:
        new_width = integer(op['width'], 1, 256, 'Width')
        new_height = integer(op['height'], 1, 256, 'Height')
        if op['anchor'] != 'top_left': fail('Resize v1 uses the top-left anchor')
    for item in doc['layers']:
        source = decode_pixels(item['pixels'], width, height)
        if op['op'] == 'crop': output = crop(source, width, rect)
        else:
            output = bytearray(new_width*new_height*4)
            copy_width = min(width, new_width)
            for y in range(min(height, new_height)):
                output[y*new_width*4:y*new_width*4+copy_width*4] = source[y*width*4:y*width*4+copy_width*4]
        item['pixels'] = packed(bytes(output))
    doc['width'], doc['height'] = new_width, new_height
