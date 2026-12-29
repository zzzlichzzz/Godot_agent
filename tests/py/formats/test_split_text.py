"""The two source inventories share decoding while raw Python scans retain CR."""
import pytest

from python.formats import python_inventory, split_text
from python.formats.gdscript import split_text as gd


@pytest.mark.parametrize('raw, scan, normalized, newline', [
    (b'\xef', '', '', '\n'), (b'\xef\xbb', '', '', '\n'),
    (b'\xef\xbb\xbfA\rB\r\nC\xff', 'A\rB\r\nC\ufffd', 'A\nB\nC\ufffd', '\r\n'),
    (b'x\ry', 'x\ry', 'x\ny', '\r'),
])
def test_split_source_decoding(raw, scan, normalized, newline):
    assert split_text.decode(raw) == scan
    assert python_inventory.decode(raw) == gd.decode(raw) == normalized
    assert gd.file_newline(raw) == newline
