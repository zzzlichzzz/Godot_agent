import copy
import base64
import pytest

from python.kernel.errors import AppError
from python.modules.graphics.animation.domain.document import new_document, validate
from python.modules.graphics.animation.domain.operations import apply_batch
from python.modules.graphics.animation.session import Session, restore
from python.modules.graphics.animation.preview import preview
from python.modules.graphics.animation.serialization import canonical, parse
from python.formats.png import decode

IDENTITY = dict(project_id='project', chat_id='chat', session_id='animation_session', document_id='anim_doc')

def doc():
    return new_document('anim_doc', 'Sonic loop', 8, 8)

def test_schema_bounds_and_shared_frame_raster():
    source = doc()
    assert source['kind'] == 'pixel_animation'
    assert source['frames'][0]['image']['id'] == 'frame_1'
    with pytest.raises(AppError): new_document('anim_doc', 'too wide', 33, 8)
    with pytest.raises(AppError):
        bad = copy.deepcopy(source); bad['frames'][0]['duration_ms'] = 19; validate(bad)
    with pytest.raises(AppError):
        bad = copy.deepcopy(source); bad['frames'][0]['image']['id'] = 'other'; validate(bad)

def test_frame_batch_is_atomic_and_nested_budget_is_bounded():
    source = doc(); before = copy.deepcopy(source)
    with pytest.raises(AppError):
        apply_batch(source, [dict(op='frame_add', id='frame_2', name='Run', duration_ms=100),
                             dict(op='frame_edit', frame='missing', operations=[dict(op='fill', layer='layer_1', at=[0, 0], color=[1, 2, 3, 255])])])
    assert source == before
    too_many = [dict(op='fill', layer='layer_1', at=[0, 0], color=[1, 2, 3, 255])] * 257
    with pytest.raises(AppError): apply_batch(source, [dict(op='frame_edit', frame='frame_1', operations=too_many)])
    assert source == before

def test_animation_history_replay_undo_redo_and_restore():
    session = Session(doc(), IDENTITY)
    operation = [dict(op='frame_add', id='frame_2', name='Contact', duration_ms=120)]
    receipt = session.transact(IDENTITY, 0, 'add_frame', operation)
    assert receipt['revision'] == 1 and len(session.document['frames']) == 2
    assert session.transact(IDENTITY, 0, 'add_frame', operation) == receipt
    with pytest.raises(AppError): session.transact(IDENTITY, 0, 'different', operation)
    session.history(IDENTITY, 1, 'undo_frame', 'undo')
    assert session.document['revision'] == 2 and len(session.document['frames']) == 1
    restored = restore(session.checkpoint())
    restored.history(IDENTITY, 2, 'redo_frame', 'redo')
    assert restored.document['revision'] == 3 and len(restored.document['frames']) == 2

@pytest.mark.parametrize('view', ['frame', 'sheet', 'onion'])
def test_preview_is_bounded_and_exact(view):
    source = apply_batch(doc(), [dict(op='frame_duplicate', frame='frame_1', id='frame_2', name='Step')])
    query = dict(view=view, scale=2)
    if view != 'sheet': query['frame'] = 'frame_1'
    result, covered = preview(source, query)
    width, height, raw = decode(base64.b64decode(result['png_b64']))
    assert width <= 256 and height <= 256 and result['image_scale'] == 2
    # Onion skin is presentation-only and must not credit neighboring frames.
    assert covered == (['frame_1', 'frame_2'] if view == 'sheet' else ([] if view == 'onion' else ['frame_1']))
    if view == 'onion': assert result['presentation_only'] is True
    assert len(raw) == width * height * 4

def test_preview_rejects_fractional_scale_and_unknown_frame():
    with pytest.raises(AppError): preview(doc(), dict(view='frame', frame='frame_1', scale=1.5))
    with pytest.raises(AppError): preview(doc(), dict(view='frame', frame='missing', scale=1))

def test_animation_serialization_is_deterministic_and_rejects_duplicate_keys():
    source = doc(); encoded = canonical(source)
    assert encoded.endswith(b'\n') and parse(encoded) == source
    with pytest.raises(AppError): parse(b'{"schema_version":1,"schema_version":1}')
