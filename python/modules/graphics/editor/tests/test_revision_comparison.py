"""Aligned revision panels are exact presentation, never new artwork or authority."""
from base64 import b64decode
import copy
import pytest
from python.formats.png import decode
from python.kernel.errors import AppError
from python.modules.graphics.editor.ai_preview import preview
from python.modules.graphics.editor.domain.document import new_document, packed
from python.modules.graphics.editor.domain.workflow import begin, change, advance

TEAL = [20, 120, 140, 255]
AMBER = [240, 150, 30, 255]
TILE = dict(x=0, y=0, width=32, height=32)


def flats():
    state = begin(new_document('comparison_test', 'Native32', 32, 32),
                  {'a': [TEAL]*3, 'b': [TEAL]*3, 'c': [AMBER]*3}, 'Three roles', 'none')
    state = change(state, [dict(op='rectangle', rect=[10, 12, 7, 1], color=TEAL, filled=True)])
    state = advance(state)
    return change(state, [dict(op='region', role='a', runs=[[12, 10, 12]]),
                          dict(op='region', role='b', runs=[[12, 13, 14]]),
                          dict(op='region', role='c', runs=[[12, 15, 16]])])


def transfer(target='b', runs=None):
    return dict(op='region_transfer', from_role='a', to_role=target,
                runs=[[12, 10, 11]] if runs is None else runs)


def comparison(before, after, **query):
    from python.modules.graphics.editor.domain.comparison import snapshot
    return preview(after, dict(TILE, compare_to_revision=before['document']['revision'], **query),
                   comparison_base=snapshot(before, after))


def panel(raw, width, rect):
    return b''.join(raw[((rect['y']+y)*width+rect['x'])*4:
                       ((rect['y']+y)*width+rect['x']+rect['width'])*4] for y in range(rect['height']))


@pytest.mark.parametrize('target,visual', [('b', 0), ('c', 2)])
def test_exact_native_panels_distinguish_rgba_and_same_color_owners(target, visual):
    before = flats(); after = change(before, [transfer(target)])
    frozen = copy.deepcopy((before, after))
    old, _ = preview(before, TILE); current, _ = preview(after, TILE)
    result, seen = comparison(before, after)
    assert (before, after) == frozen and seen == list(range(1024))
    for key in ('tile', 'palette', 'indices', 'mask'):
        assert result[key] == current[key]
    report = result['comparison']
    assert (report['from_revision'], report['to_revision']) == (3, 4)
    assert report['visual_changed_pixels'] == visual and report['region_changed_pixels'] == 2
    assert report['region_changed_runs'] == [[12, 10, 11]]
    assert report['visual_changed_runs'] == ([[12, 10, 11]] if visual else [])
    assert result['image_layout'] == 'comparison_2x2' and report['presentation_only']
    width, height, raw = decode(b64decode(result['png_b64']))
    assert (width, height) == (64, 64)
    assert panel(raw, width, report['panels']['before']) == decode(b64decode(old['png_b64']))[2]
    assert panel(raw, width, report['panels']['after']) == decode(b64decode(current['png_b64']))[2]
    for name, count, color in [('rgba_changes', visual, [255, 0, 255, 255]),
                                ('ownership_changes', 2, [0, 255, 255, 255])]:
        pixels = panel(raw, width, report['panels'][name])
        assert sum(bool(a) for a in pixels[3::4]) == count
        assert {tuple(pixels[i:i+4]) for i in range(0, len(pixels), 4)} <= {tuple(color), (0, 0, 0, 0)}


def test_native32_comparison_scale4_is_exact_nn_and_obeys_existing_edge_limit():
    before = flats(); after = change(before, [transfer('c')])
    native, seen = comparison(before, after)
    enlarged, covered = comparison(before, after, scale=4)
    w, h, raw = decode(b64decode(native['png_b64']))
    ow, oh, output = decode(b64decode(enlarged['png_b64']))
    assert (ow, oh) == (256, 256) and covered == seen
    for y in range(oh):
        for x in range(ow):
            assert output[(y*ow+x)*4:(y*ow+x+1)*4] == raw[(y//4*w+x//4)*4:(y//4*w+x//4+1)*4]
    assert enlarged['comparison']['panels']['after'] == dict(x=128, y=0, width=128, height=128)
    with pytest.raises(AppError):
        comparison(before, after, scale=8)


def test_checkerboard_and_crop_keep_source_coordinates_counts_and_inspection():
    before = flats(); after = change(before, [transfer('c')])
    from python.modules.graphics.editor.domain.comparison import snapshot
    query = dict(x=15, y=12, width=2, height=1, compare_to_revision=3, background='checkerboard')
    result, seen = preview(after, query, comparison_base=snapshot(before, after))
    assert seen == [12*32+15, 12*32+16]
    assert result['comparison']['visual_changed_pixels'] == 2
    assert result['comparison']['shown_visual_changed_pixels'] == 0
    assert result['comparison']['shown_region_changed_pixels'] == 0
    assert result['image_rect'] == dict(x=15, y=12, width=2, height=1)
    assert decode(b64decode(result['png_b64']))[:2] == (4, 2)


def test_all_checkerboard_panels_composite_partial_alpha_at_the_same_source_origin():
    doc = new_document('partial_test', 'Partial', 8, 8); raw = bytearray(8*8*4)
    raw[(2*8+3)*4:(2*8+3)*4+4] = bytes([24, 110, 180, 128])
    doc['layers'][0]['pixels'] = packed(raw)
    before = begin(doc, {'a': [TEAL]*3}, 'Partial-alpha source', 'none')
    after = change(before, [dict(op='paint', points=[[4, 3]], color=TEAL, size=1)])
    from python.modules.graphics.editor.domain.comparison import snapshot
    result, _ = preview(after, dict(x=3, y=2, width=3, height=3, background='checkerboard',
                                   compare_to_revision=0), comparison_base=snapshot(before, after))
    width, _, board_raw = decode(b64decode(result['png_b64']))
    for name, rect in result['comparison']['panels'].items():
        shown = panel(board_raw, width, rect)
        for y in range(3):
            for x in range(3):
                gray = 232 if ((x+3)//4+(y+2)//4) % 2 == 0 else 208
                color = [0, 0, 0, 0]
                if name in ('before', 'after') and (x, y) == (0, 0): color = [24, 110, 180, 128]
                if (x, y) == (1, 1):
                    if name == 'after': color = TEAL
                    elif name == 'rgba_changes': color = [255, 0, 255, 255]
                expected = [(v*color[3]+gray*(255-color[3])+127)//255 for v in color[:3]]+[255]
                assert list(shown[(y*3+x)*4:(y*3+x+1)*4]) == expected


def test_comparison_canvas_does_not_credit_unaddressed_source_tiles():
    before = begin(new_document('canvas_test', 'Canvas', 64, 64), {'a': [TEAL]*3}, 'Large', 'none')
    after = change(before, [dict(op='paint', points=[[40, 40]], color=TEAL, size=1)])
    from python.modules.graphics.editor.domain.comparison import snapshot
    shown, seen = preview(after, dict(x=0, y=0, width=16, height=16, view='canvas', scale=2,
                                     compare_to_revision=0), comparison_base=snapshot(before, after))
    assert seen == [y*64+x for y in range(16) for x in range(16)]
    assert shown['image_rect'] == dict(x=0, y=0, width=64, height=64)
    assert shown['comparison']['shown_visual_changed_pixels'] == 1
    assert decode(b64decode(shown['png_b64']))[:2] == (256, 256)


@pytest.mark.parametrize('revision', [True, -1, 3.0, '3', None, {}, []])
def test_comparison_revision_is_a_strict_nonnegative_integer(revision):
    state = flats()
    with pytest.raises(AppError) as error:
        preview(state, dict(TILE, compare_to_revision=revision))
    assert error.value.kind == 'invalid_input'


def test_comparison_requires_the_exact_latest_pair_and_never_silently_falls_back():
    from python.modules.graphics.editor.domain.comparison import snapshot
    before = flats(); after = change(before, [transfer()]); base = snapshot(before, after)
    with pytest.raises(AppError) as missing:
        preview(after, dict(TILE, compare_to_revision=3))
    assert missing.value.kind == 'unavailable'
    with pytest.raises(AppError) as stale:
        preview(after, dict(TILE, compare_to_revision=2), comparison_base=base)
    assert stale.value.kind == 'stale_plan'
    with pytest.raises(AppError):
        preview(advance(after), dict(TILE, compare_to_revision=3), comparison_base=base)
    plain, _ = preview(after, TILE, comparison_base=base)
    assert 'comparison' not in plain and 'image_layout' not in plain
