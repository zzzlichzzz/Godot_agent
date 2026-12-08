"""Independent nonblank RGBA and nearest-neighbor expectations, not output snapshots."""
import copy
from base64 import b64decode

import pytest

from python.formats.png import decode
from python.kernel.errors import AppError
from python.modules.graphics.animation.domain.document import new_document
from python.modules.graphics.animation.domain.operations import apply_batch
from python.modules.graphics.animation.preview import preview


def fixture():
    return apply_batch(new_document('anim_pixels', 'Exact', 4, 4), [
        dict(op='frame_edit', frame='frame_1', operations=[
            dict(op='runs', layer='layer_1', runs=[[0, 1, 2]], color=[240, 30, 20, 255])]),
        dict(op='frame_duplicate', frame='frame_1', id='frame_2', name='Next'),
        dict(op='frame_edit', frame='frame_2', operations=[
            dict(op='runs', layer='layer_1', runs=[[3, 0, 0]], color=[20, 90, 230, 128])])])


def expected(second=False):
    raw = bytearray(4*4*4); raw[4:12] = bytes([240, 30, 20, 255])*2
    if second: raw[48:52] = bytes([20, 90, 230, 128])
    return bytes(raw)


@pytest.mark.parametrize('scale', [1, 3, 8])
def test_nonblank_frame_rgba_and_integer_replication(scale):
    source = fixture(); before = copy.deepcopy(source)
    result, covered = preview(source, dict(view='frame', frame='frame_2', scale=scale))
    w, h, raw = decode(b64decode(result['png_b64']))
    assert (w, h) == (4*scale, 4*scale) and covered == ['frame_2']
    oracle = expected(True)
    for y in range(h):
        for x in range(w):
            at = ((y//scale)*4+x//scale)*4
            assert raw[(y*w+x)*4:(y*w+x+1)*4] == oracle[at:at+4]
    assert source == before
    assert [[result['palette'][i] for i in row] for row in result['indices']] == [
        [list(oracle[(y*4+x)*4:(y*4+x+1)*4]) for x in range(4)] for y in range(4)]


def test_nonblank_sheet_layout_and_checkerboard_never_modify_source():
    source = fixture(); before = copy.deepcopy(source)
    result, coverage = preview(source, dict(view='sheet', scale=1))
    w, h, raw = decode(b64decode(result['png_b64']))
    assert (w, h) == (8, 4) and coverage == ['frame_1', 'frame_2']
    assert raw == b''.join(expected()[y*16:(y+1)*16]+expected(True)[y*16:(y+1)*16] for y in range(4))
    checker, _ = preview(source, dict(view='frame', frame='frame_2', scale=1, background='checkerboard'))
    _, _, shown = decode(b64decode(checker['png_b64']))
    assert shown[:4] == bytes([104, 104, 104, 255])
    assert shown[48:52] == bytes([(c*128+104*127+127)//255 for c in [20, 90, 230]]+[255])
    assert source == before


@pytest.mark.parametrize('drawing', [
    dict(op='shift', layer='layer_1', rect=[1, 0, 2, 1], dx=2, dy=0),
    dict(op='runs', layer='layer_1', runs=[[0, 3, 4]], color=[1, 2, 3, 255]),
    dict(op='patch', layer='layer_1', rect=[0, 0, 2, 1], rows=[[0]]),
    dict(op='resize', width=2, height=2, anchor='center'),
    dict(op='polygon', layer='layer_1', points=[[0, 0], [3, 0], [4, 2]], color=[1, 2, 3, 255]),
])
def test_bad_drawing_after_good_operation_is_atomic(drawing):
    source = fixture(); before = copy.deepcopy(source)
    with pytest.raises(AppError):
        apply_batch(source, [dict(op='frame_set', frame='frame_1', changes=dict(name='Must not persist')),
            dict(op='frame_edit', frame='frame_1', operations=[drawing])])
    assert source == before
