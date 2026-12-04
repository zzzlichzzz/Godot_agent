"""Pure revision/history invariants; disk/native adapters are integration acceptance."""
import pytest
from python.kernel.errors import AppError
from python.modules.graphics.editor.domain.document import decode_pixels, new_document
from python.modules.graphics.editor.session import Session, restore


def test_monotonic_history_detached_state_and_atomic_failure():
    identity = dict(project_id='project', chat_id='chat', session_id='session', document_id='art')
    session = Session(new_document('art', 'Pixels', 2, 2), identity)
    operations = [dict(op='fill', layer='layer_1', at=[0, 0], color=[255, 0, 0, 255])]
    receipt = session.transact(identity, 0, 'paint', operations)
    assert session.transact(identity, 0, 'paint', operations) == receipt
    before = session.checkpoint()
    with pytest.raises(AppError): session.transact(identity, 0, 'stale', operations)
    assert session.checkpoint() == before
    session.history(identity, 1, 'undo', 'undo')
    assert decode_pixels(session.document['layers'][0]['pixels'], 2, 2) == bytes(16)
    session = restore(session.checkpoint()); session.history(identity, 2, 'redo', 'redo')
    assert session.document['revision'] == 3
    assert decode_pixels(session.document['layers'][0]['pixels'], 2, 2) == bytes([255, 0, 0, 255])*4
    checkpoint = session.checkpoint(); checkpoint['document']['name'] = 'Foreign'
    assert session.document['name'] == 'Pixels'
