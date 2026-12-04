"""Bounded, pure PNG RGBA8 interchange. No image libraries, IO or executable metadata."""
import struct
import zlib

MAX_EDGE = 256
MAX_FILE = 8 * 1024 * 1024
SIGNATURE = b'\x89PNG\r\n\x1a\n'


def dimensions(width, height):
    if any(type(v) is not int or not 1 <= v <= MAX_EDGE for v in (width, height)):
        raise ValueError('PNG dimensions must be 1..256')


def _chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind+data))


def encode(width, height, rgba):
    dimensions(width, height)
    if not isinstance(rgba, bytes) or len(rgba) != width*height*4:
        raise ValueError('Invalid RGBA8 byte count')
    rows = b''.join(b'\x00'+rgba[y*width*4:(y+1)*width*4] for y in range(height))
    return (SIGNATURE + _chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + _chunk(b'IDAT', zlib.compress(rows, 9)) + _chunk(b'IEND', b''))


def _chunks(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_FILE or not raw.startswith(SIGNATURE):
        raise ValueError('Invalid or oversized PNG')
    offset, result = 8, []
    while offset < len(raw):
        if offset + 12 > len(raw): raise ValueError('Truncated PNG chunk')
        size = struct.unpack_from('>I', raw, offset)[0]
        if size > MAX_FILE or offset + 12 + size > len(raw): raise ValueError('Truncated PNG data')
        kind, data = raw[offset+4:offset+8], raw[offset+8:offset+8+size]
        crc = struct.unpack_from('>I', raw, offset+8+size)[0]
        if zlib.crc32(kind+data) != crc: raise ValueError('PNG CRC mismatch')
        result.append((kind, data))
        offset += size + 12
        if kind == b'IEND':
            if data or offset != len(raw): raise ValueError('Data after PNG end')
            break
    if not result or result[0][0] != b'IHDR' or result[-1][0] != b'IEND':
        raise ValueError('PNG must start with IHDR and end with IEND')
    if sum(kind == b'IHDR' for kind, _ in result) != 1: raise ValueError('Duplicate PNG header')
    return result


def _paeth(a, b, c):
    p = a+b-c
    distances = (abs(p-a), abs(p-b), abs(p-c))
    return (a, b, c)[distances.index(min(distances))]


def _unfilter(packed, width, height, channels):
    stride = width*channels
    output, previous = bytearray(), bytearray(stride)
    for y in range(height):
        start = y*(stride+1)
        kind, row = packed[start], bytearray(packed[start+1:start+1+stride])
        if kind > 4: raise ValueError('Unknown PNG row filter')
        for i in range(stride):
            left = row[i-channels] if i >= channels else 0
            above, corner = previous[i], previous[i-channels] if i >= channels else 0
            predictor = (0, left, above, (left+above)//2, _paeth(left, above, corner))[kind]
            row[i] = (row[i]+predictor) & 255
        output.extend(row)
        previous = row
    return bytes(output)


def decode(raw):
    chunks = _chunks(raw)
    header = chunks[0][1]
    if len(header) != 13: raise ValueError('Invalid PNG header')
    width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', header)
    dimensions(width, height)
    if depth != 8 or compression or filtering or interlace or color not in (0, 2, 3, 4, 6):
        raise ValueError('Use non-interlaced 8-bit PNG (RGBA, RGB, grayscale or indexed)')
    palette, transparency, data, data_ended = b'', b'', bytearray(), False
    for kind, value in chunks[1:-1]:
        if kind == b'IDAT':
            if data_ended: raise ValueError('Non-contiguous PNG image data')
            data.extend(value)
        else:
            if data: data_ended = True
            if kind in (b'PLTE', b'tRNS') and data: raise ValueError('Late PNG palette')
            if kind == b'PLTE':
                if palette or not value or len(value) % 3 or len(value) > 768:
                    raise ValueError('Invalid PNG palette')
                palette = value
            elif kind == b'tRNS':
                if transparency: raise ValueError('Duplicate PNG transparency')
                transparency = value
            elif not kind[0] & 32: raise ValueError('Unsupported critical PNG chunk')
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    expected = height*(width*channels+1)
    try:
        stream = zlib.decompressobj()
        packed = stream.decompress(bytes(data), expected+1)
        if len(packed) != expected or not stream.eof or stream.unused_data or stream.unconsumed_tail:
            raise ValueError('Invalid or oversized PNG pixel stream')
    except zlib.error as exc:
        raise ValueError('Invalid PNG compression') from exc
    source = _unfilter(packed, width, height, channels)
    if color == 6:
        if transparency: raise ValueError('RGBA PNG cannot contain tRNS')
        return width, height, source
    if color == 3 and (not palette or len(transparency) > len(palette)//3):
        raise ValueError('Missing or invalid indexed PNG palette')
    if transparency and color in (0, 2) and len(transparency) != {0: 2, 2: 6}[color]:
        raise ValueError('Invalid PNG transparency key')
    if color == 4 and transparency: raise ValueError('Gray-alpha PNG cannot contain tRNS')
    result = bytearray()
    for offset in range(0, len(source), channels):
        sample = source[offset:offset+channels]
        if color == 3:
            index = sample[0]
            if index*3+3 > len(palette): raise ValueError('PNG palette index out of range')
            result.extend(palette[index*3:index*3+3])
            result.append(transparency[index] if index < len(transparency) else 255)
        else:
            rgb = sample[:3] if color == 2 else sample[:1]*3
            alpha = sample[1] if color == 4 else 255
            key = b''.join(bytes((0, v)) for v in (sample[:3] if color == 2 else sample[:1]))
            if transparency == key: alpha = 0
            result.extend(rgb + bytes((alpha,)))
    return width, height, bytes(result)
