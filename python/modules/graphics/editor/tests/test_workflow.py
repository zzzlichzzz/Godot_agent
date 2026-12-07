"""Independent stage/region pixel expectations; no IO or transport doubles."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import new_document, decode_pixels
from python.modules.graphics.editor.domain.workflow import begin, change, advance, inspect_stage
from python.modules.graphics.editor.domain.raster import composite

ROLES = {'body': [[10, 20, 60, 255], [20, 60, 200, 255], [100, 160, 255, 255]]}


def start():
    return begin(new_document('art_test', 'Test', 4, 4), ROLES, 'A readable blue figure', 'top_left')


def silhouette():
    return change(start(), [dict(op='rectangle', rect=[1, 1, 2, 2], color=[0, 0, 0, 255], filled=True)])


def test_silhouette_regions_ramps_and_complete_stages_have_exact_pixels():
    original = new_document('art_test', 'Test', 4, 4)
    state = silhouette()
    assert inspect_stage(state)['opaque_pixels'] == 4
    state = advance(state)
    state = change(state, [dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 2]])])
    pixels = decode_pixels(next(l for l in state['document']['layers'] if l['id'] == state['layers']['flats'])['pixels'], 4, 4)
    assert pixels[20:28] == bytes([20, 60, 200, 255])*2 and pixels[:20] == bytes(20)
    state = advance(state)
    state = change(state, [dict(op='shade', role='body', tone='shadow', runs=[[2, 1, 2]]),
                           dict(op='shade', role='body', tone='light', runs=[[1, 1, 1]])])
    state = advance(advance(state))
    assert state['phase'] == 'ready'
    assert state['document']['layers'][0] == original['layers'][0]
    assert not next(l for l in state['document']['layers'] if l['id'] == state['layers']['silhouette'])['visible']
    # Every stage, including opaque palette colors, preserves the character's exterior alpha.
    rgba = composite(state['document'])
    assert list(rgba[3::4]) == [0, 0, 0, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 0, 0, 0]


def test_uncovered_silhouette_and_out_of_mask_shading_refuse_without_mutation():
    state = advance(silhouette())
    before = copy.deepcopy(state)
    with pytest.raises(AppError): advance(state)
    with pytest.raises(AppError): change(state, [dict(op='region', role='body', runs=[[0, 0, 1]])])
    assert state == before
    state = change(state, [dict(op='region', role='body', runs=[[1, 1, 2], [2, 1, 2]])])
    state = advance(state); before = copy.deepcopy(state)
    with pytest.raises(AppError):
        change(state, [dict(op='shade', role='body', tone='shadow', runs=[[1, 1, 1]]),
                       dict(op='shade', role='body', tone='light', runs=[[0, 0, 0]])])
    assert state == before


def test_wrong_stage_arbitrary_colors_and_foreign_layer_are_rejected():
    state = start()
    for operation in [dict(op='region', role='body', runs=[[1, 1, 1]]),
                      dict(op='paint', layer='layer_1', points=[[0, 0]], color=[0, 0, 0, 255], size=1)]:
        with pytest.raises(AppError): change(state, [operation])
    with pytest.raises(AppError): advance(state)
    with pytest.raises(AppError): begin(new_document('large', 'Large', 128, 128), ROLES, 'x', 'top_left')


@pytest.mark.parametrize('width,height', [(1, 64), (64, 64), (65, 1), (65, 64), (128, 1), (128, 64)])
def test_bounded_horizontal_canvas_preserves_exact_dimensions_and_source(width, height):
    source = new_document('rectangle', 'Synthetic rectangle', width, height); before = copy.deepcopy(source)
    state = begin(source, ROLES, 'Exact native dimensions', 'none')
    assert (state['document']['width'], state['document']['height']) == (width, height)
    assert state['document']['layers'][0] == before['layers'][0] and source == before
    assert len(state['document']['layers']) == 6 and composite(state['document']) == bytes(width*height*4)


@pytest.mark.parametrize('width,height', [(129, 1), (129, 64), (1, 65), (64, 65), (65, 65), (64, 128)])
def test_bounded_horizontal_canvas_refuses_width_height_and_portrait_extensions(width, height):
    source = new_document('outside', 'Outside bounded drawing', width, height); before = copy.deepcopy(source)
    with pytest.raises(AppError) as error: begin(source, ROLES, 'Refuse without resizing', 'none')
    assert error.value.kind == 'invalid_input' and source == before
