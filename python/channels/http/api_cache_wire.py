"""Bounded API-only wire decoding; never changes the global HTTP body limit."""
import base64
import binascii
import zlib

from python.kernel.errors import AppError

MAX_ENCODED = 900_000
MAX_EXPANDED = 8 * 1024 * 1024


def decode_classes(data, loads):
    """Accept a legacy dictionary or exactly one complete gzip/strict-JSON frame."""
    classes = data.get('classes')
    if 'classes_gzip_base64' in data:
        encoded = data['classes_gzip_base64']
        if 'classes' in data or not isinstance(encoded, str) or len(encoded) > MAX_ENCODED:
            raise AppError('invalid_input', 'Invalid API cache transfer')
        try:
            compressed = base64.b64decode(encoded, validate=True)
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            raw = decoder.decompress(compressed, MAX_EXPANDED + 1)
            if (len(raw) > MAX_EXPANDED or decoder.unconsumed_tail
                    or not decoder.eof or decoder.unused_data):
                raise ValueError('Incomplete, oversized or ambiguous gzip frame')
            classes = loads(raw)
        except (ValueError, UnicodeError, RecursionError, binascii.Error, zlib.error) as error:
            raise AppError('invalid_input', 'Invalid API cache transfer') from error
    if not isinstance(classes, dict) or not classes:
        raise AppError('invalid_input', 'Empty or invalid class dictionary')
    return classes
