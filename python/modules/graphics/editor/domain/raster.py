"""Bounded integer pixel primitives, normal source-over and rectangular clipboard."""
from .document import decode_pixels, integer, fail


def point(value, width, height):
    if not isinstance(value, list) or len(value) != 2: fail('Expected pixel coordinate [x,y]')
    return integer(value[0], 0, width-1, 'X'), integer(value[1], 0, height-1, 'Y')


def rectangle(value, width, height):
    if not isinstance(value, list) or len(value) != 4: fail('Expected rectangle [x,y,w,h]')
    x, y = point(value[:2], width, height)
    w = integer(value[2], 1, width-x, 'Rectangle width')
    h = integer(value[3], 1, height-y, 'Rectangle height')
    return x, y, w, h


def line(a, b):
    x, y = a; bx, by = b
    dx, dy = abs(bx-x), -abs(by-y)
    sx, sy = (1 if x < bx else -1), (1 if y < by else -1)
    error = dx+dy
    while True:
        yield x, y
        if x == bx and y == by: break
        twice = 2*error
        if twice >= dy: error += dy; x += sx
        if twice <= dx: error += dx; y += sy


def put(raw, width, height, x, y, color, size=1):
    start = -(size//2)
    for yy in range(max(0, y+start), min(height, y+start+size)):
        for xx in range(max(0, x+start), min(width, x+start+size)):
            index = (yy*width+xx)*4
            raw[index:index+4] = color


def flood(raw, width, height, at, color):
    x, y = at
    old = raw[(y*width+x)*4:(y*width+x)*4+4]
    if old == color: return
    pending = [y*width+x]
    while pending:
        p = pending.pop()
        if raw[p*4:p*4+4] != old: continue
        raw[p*4:p*4+4] = color
        x, y = p % width, p // width
        if x: pending.append(p-1)
        if x+1 < width: pending.append(p+1)
        if y: pending.append(p-width)
        if y+1 < height: pending.append(p+width)


def crop(raw, width, rect):
    x, y, w, h = rect
    return b''.join(raw[((y+dy)*width+x)*4:((y+dy)*width+x+w)*4] for dy in range(h))


def composite(doc):
    width, height = doc['width'], doc['height']
    output = bytearray(width*height*4)
    for item in doc['layers']:
        if not item['visible'] or not item['opacity']: continue
        source = decode_pixels(item['pixels'], width, height)
        opacity = item['opacity']
        for i in range(0, len(output), 4):
            alpha = (source[i+3]*opacity+127)//255
            if not alpha: continue
            dest = output[i+3]
            denominator = alpha*255+dest*(255-alpha)
            for c in range(3):
                output[i+c] = (source[i+c]*alpha*255 + output[i+c]*dest*(255-alpha)
                               + denominator//2)//denominator
            output[i+3] = (denominator+127)//255
    return bytes(output)
