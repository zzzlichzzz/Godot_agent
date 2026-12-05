"""A full-canvas visual context never grants inspection of unseen tile pixels."""
from base64 import b64decode
import copy
import pytest
from python.formats.png import decode
from python.kernel.errors import AppError
from python.modules.graphics.editor.ai_preview import preview
from python.modules.graphics.editor.domain.document import new_document, packed
from python.modules.graphics.editor.domain.workflow import begin, change


def drawing():
    return change(begin(new_document('preview_test', 'Preview', 48, 48),
        {'blue': [[0, 0, 32, 255], [0, 32, 192, 255], [96, 160, 255, 255]]},
        'Separated landmarks', 'top_left'), [
            dict(op='rectangle', rect=[1, 1, 2, 2], color=[0, 0, 32, 255], filled=True),
            dict(op='rectangle', rect=[40, 40, 2, 2], color=[0, 0, 32, 255], filled=True)])


def test_canvas_view_keeps_exact_tile_feedback_and_only_tile_inspection():
    state = drawing(); before = copy.deepcopy(state)
    tile = dict(x=0, y=0, width=24, height=24)
    old, seen = preview(state, tile)
    whole, covered = preview(state, dict(tile, view='canvas'))
    assert state == before
    assert whole['tile'] == tile and whole['indices'] == old['indices'] and whole['mask'] == old['mask']
    assert whole['palette'] == old['palette']
    assert covered == seen and len(covered) == 24*24 and 40*48+40 not in covered
    assert whole['image_rect'] == dict(x=0, y=0, width=48, height=48)
    width, height, rgba = decode(b64decode(whole['png_b64']))
    assert (width, height) == (48, 48)
    assert rgba[(40*48+40)*4:(40*48+40)*4+4] == bytes([0, 0, 32, 255])
    assert decode(b64decode(old['png_b64']))[:2] == (24, 24)
    assert 'image_rect' not in old


@pytest.mark.parametrize('view,edge', [('tile', 4), ('canvas', 48)])
def test_integer_preview_scale_repeats_pixels_without_expanding_inspection(view, edge):
    state = drawing()
    query = dict(x=0, y=0, width=4, height=4, view=view)
    original, seen = preview(state, query)
    enlarged, covered = preview(state, dict(query, scale=4))
    assert covered == seen and len(covered) == 16
    width, height, raw = decode(b64decode(original['png_b64']))
    out_width, out_height, pixels = decode(b64decode(enlarged['png_b64']))
    assert width == height == edge
    assert out_width == out_height == edge*4
    assert enlarged['image_scale'] == 4
    assert enlarged['indices'] == original['indices'] and enlarged['mask'] == original['mask']
    for y in range(out_height):
        for x in range(out_width):
            offset = (y//4*width+x//4)*4
            assert pixels[(y*out_width+x)*4:(y*out_width+x)*4+4] == raw[offset:offset+4]


@pytest.mark.parametrize('scale', [0, -1, 9, True, 1.5, '4', None])
def test_preview_refuses_invalid_scale(scale):
    with pytest.raises(AppError):
        preview(drawing(), dict(x=0, y=0, width=4, height=4, scale=scale))


def test_preview_scale_obeys_image_size_bound():
    with pytest.raises(AppError):
        preview(drawing(), dict(x=0, y=0, width=4, height=4, view='canvas', scale=8))


@pytest.mark.parametrize('extra', [dict(view='unknown'), dict(view=True), dict(view=None), dict(path='x')])
def test_canvas_view_does_not_expand_query_or_tile_bounds(extra):
    with pytest.raises(AppError):
        preview(drawing(), dict(x=0, y=0, width=24, height=24, **extra))
    with pytest.raises(AppError):
        preview(drawing(), dict(x=0, y=0, width=48, height=48, view='canvas'))


@pytest.mark.parametrize('view', ['tile', 'canvas'])
@pytest.mark.parametrize('scale', [1, 4])
def test_checkerboard_is_presentation_only_with_source_anchored_cells(view, scale):
    state = drawing(); before = copy.deepcopy(state)
    query = dict(x=1, y=1, width=6, height=6, view=view, scale=scale)
    original, seen = preview(state, query)
    explicit, explicit_seen = preview(state, dict(query, background='transparent'))
    shown, covered = preview(state, dict(query, background='checkerboard'))
    assert explicit == original and explicit_seen == seen
    assert state == before and covered == seen and len(covered) == 36
    assert shown['image_background'] == 'checkerboard' and 'image_background' not in original
    for key in ('tile', 'palette', 'indices', 'mask'):
        assert shown[key] == original[key]
    width, height, rgba = decode(b64decode(original['png_b64']))
    assert decode(b64decode(shown['png_b64']))[:2] == (width, height)
    pixels = decode(b64decode(shown['png_b64']))[2]
    image_x, image_y = (0, 0) if view == 'canvas' else (1, 1)
    for yy in range(height):
        for xx in range(width):
            at = (yy*width+xx)*4
            color = rgba[at:at+4]
            gray = 232 if ((image_x+xx//scale)//4+(image_y+yy//scale)//4) % 2 == 0 else 208
            expected = bytes([(channel*color[3]+gray*(255-color[3])+127)//255 for channel in color[:3]]+[255])
            assert pixels[at:at+4] == expected
    assert 0 in rgba[3::4] and set(pixels[3::4]) == {255}


def test_checkerboard_blends_partial_alpha_without_changing_the_source():
    doc = new_document('partial_alpha', 'Existing translucent art', 8, 8)
    raw = bytearray(8*8*4)
    raw[:4] = bytes([80, 160, 240, 128])
    raw[4:8] = bytes([7, 99, 55, 0])
    raw[16:20] = bytes([0, 8, 32, 255])
    doc['layers'][0]['pixels'] = packed(raw)
    state = begin(doc, {'blue': [[0, 0, 32, 255], [0, 32, 192, 255], [96, 160, 255, 255]]},
                  'Review existing alpha', 'top_left')
    before = copy.deepcopy(state)
    query = dict(x=0, y=0, width=8, height=8)
    original, seen = preview(state, query)
    shown, covered = preview(state, dict(query, background='checkerboard'))
    pixels = decode(b64decode(shown['png_b64']))[2]
    expected = bytes([(channel*128+232*127+127)//255 for channel in (80, 160, 240)]+[255])
    assert pixels[:4] == expected
    assert pixels[4:8] == bytes([232, 232, 232, 255])
    assert pixels[16:20] == bytes([0, 8, 32, 255])
    assert pixels[20:24] == bytes([208, 208, 208, 255])
    assert shown['palette'] == original['palette'] and [80, 160, 240, 128] in shown['palette']
    assert state == before and covered == seen
    assert preview(state, query)[0] == original


@pytest.mark.parametrize('background', ['white', '', None, True, 1, {}, ['checkerboard']])
def test_preview_refuses_unsupported_backgrounds_without_changing_state(background):
    state = drawing(); before = copy.deepcopy(state)
    with pytest.raises(AppError):
        preview(state, dict(x=0, y=0, width=4, height=4, background=background))
    assert state == before
