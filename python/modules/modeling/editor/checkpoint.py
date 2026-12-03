"""Checked, data-only durable representation of the core's own session state."""
from collections import OrderedDict
from copy import deepcopy
from .domain.document import fail, ident, keys, validate
from .serialization import canonical
from .session import HISTORY_BYTES, HISTORY_LIMIT, RECEIPTS, Session, fingerprint


def checkpoint(session):
    return deepcopy(dict(version=1, identity=session.identity, document=session.document,
                         undo=session._undo, redo=session._redo,
                         receipts=list(session._receipts.items()),
                         expired=session._expired.hex(), closed=session.closed))


def restore(value):
    fields = {'version','identity','document','undo','redo','receipts','expired','closed'}
    keys(value, fields, fields)
    if value['version'] != 1 or type(value['closed']) is not bool:
        fail('Unsupported or corrupt session checkpoint.', 'conflict')
    session = Session(value['document'], value['identity'])
    for name in ('undo','redo'):
        rows = value[name]
        if not isinstance(rows, list) or len(rows)>HISTORY_LIMIT:
            fail('Corrupt session history.', 'conflict')
        checked = [validate(row) for row in rows]
        if any(row['model_id'] != session.identity['model_id'] or
               row['revision'] >= session.document['revision'] for row in checked):
            fail('Foreign or non-monotonic session history.', 'conflict')
        setattr(session, '_'+name, checked)
    if len(session._undo)+len(session._redo)>HISTORY_LIMIT or sum(
            len(canonical(row)) for row in session._undo+session._redo+[session.document])>HISTORY_BYTES:
        fail('Session history budget exceeded.', 'conflict')
    rows = value['receipts']
    if not isinstance(rows, list) or len(rows)>RECEIPTS:
        fail('Corrupt idempotency receipts.', 'conflict')
    receipts = OrderedDict()
    for row in rows:
        if not isinstance(row, (list,tuple)) or len(row)!=2:
            fail('Corrupt idempotency receipt.', 'conflict')
        request_id, receipt = row
        ident(request_id)
        if request_id in receipts or not isinstance(receipt, (list,tuple)) or len(receipt)!=2:
            fail('Corrupt idempotency receipt.', 'conflict')
        body, response = receipt
        if not isinstance(body, str) or len(body)!=64 or any(c not in '0123456789abcdef' for c in body):
            fail('Corrupt idempotency fingerprint.', 'conflict')
        if not isinstance(response, dict):
            fail('Corrupt idempotency response.', 'conflict')
        fingerprint(response)
        receipts[request_id] = deepcopy(receipt)
    expired = value['expired']
    if not isinstance(expired, str) or len(expired)!=16384:
        fail('Corrupt expired request index.', 'conflict')
    try:
        session._expired = bytearray.fromhex(expired)
    except ValueError:
        fail('Corrupt expired request index.', 'conflict')
    session._receipts, session.closed = receipts, value['closed']
    return session


def reopen(value, session_id):
    value = checkpoint(restore(value))
    value['identity']['session_id'] = ident(session_id)
    value.update(receipts=[], expired=bytearray(8192).hex(), closed=False)
    return restore(value)
