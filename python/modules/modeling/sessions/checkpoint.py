"""Checked, data-only durable representation of the core's own session state."""
from collections import OrderedDict
from copy import deepcopy
from .session import HISTORY_BYTES, HISTORY_LIMIT, RECEIPTS, Draft, Session, _digest_validated, fingerprint


def checkpoint(session):
    value = dict(version=1, identity=session.identity, document=session.document,
                 undo=session._undo, redo=session._redo,
                 receipts=list(session._receipts.items()),
                 expired=session._expired.hex(), closed=session.closed)
    if isinstance(session, Draft):
        value.update(kind='draft', draft_id=session.draft_id,
                     owner_identity=session.owner_identity, base_digest=session.base_digest,
                     base_document=session._base_document)
    return deepcopy(value)


def restore(value, core):
    draft = isinstance(value, dict) and isinstance(value.get('identity'), dict) and \
        set(value['identity']) == {'project_id','chat_id','session_id','model_id','draft_id'}
    fields = {'version','identity','document','undo','redo','receipts','expired','closed'}
    if draft:
        fields |= {'kind','draft_id','owner_identity','base_digest','base_document'}
    core.require_keys(value, fields, fields)
    if value['version'] != 1 or type(value['closed']) is not bool:
        core.model_error('Unsupported or corrupt session checkpoint.', 'conflict')
    if draft:
        if value['kind'] != 'draft' or value['identity'].get('draft_id') != value['draft_id']:
            core.model_error('Corrupt modeling draft identity.', 'conflict')
        owner = value['owner_identity']
        if not isinstance(owner, dict) or set(owner) != {'project_id','chat_id','session_id','model_id'}:
            core.model_error('Corrupt modeling draft owner.', 'conflict')
        base = core.validate(value['base_document'])
        session = Draft(value['document'], owner, value['draft_id'], core)
        if session.identity != value['identity']:
            core.model_error('Corrupt modeling draft identity.', 'conflict')
        if value['base_digest'] != _digest_validated(core, base):
            core.model_error('Corrupt modeling draft base digest.', 'conflict')
        if base['model_id'] != value['document']['model_id'] or base['revision']>session.document['revision']:
            core.model_error('Corrupt modeling draft base model.', 'conflict')
        session._base_document = deepcopy(base)
        session.base_digest = value['base_digest']
    else:
        session = Session(value['document'], value['identity'], core)
    for name in ('undo','redo'):
        rows = value[name]
        if not isinstance(rows, list) or len(rows)>HISTORY_LIMIT:
            core.model_error('Corrupt session history.', 'conflict')
        checked = [core.validate(row) for row in rows]
        if any(row['model_id'] != session.identity['model_id'] or
               row['revision'] >= session.document['revision'] for row in checked):
            core.model_error('Foreign or non-monotonic session history.', 'conflict')
        setattr(session, '_'+name, checked)
    if len(session._undo)+len(session._redo)>HISTORY_LIMIT or sum(
            len(core.serialize_owned(row)) for row in session._undo+session._redo+[session._document])>HISTORY_BYTES:
        core.model_error('Session history budget exceeded.', 'conflict')
    rows = value['receipts']
    if not isinstance(rows, list) or len(rows)>RECEIPTS:
        core.model_error('Corrupt idempotency receipts.', 'conflict')
    receipts = OrderedDict()
    for row in rows:
        if not isinstance(row, (list,tuple)) or len(row)!=2:
            core.model_error('Corrupt idempotency receipt.', 'conflict')
        request_id, receipt = row
        core.validate_identifier(request_id)
        if request_id in receipts or not isinstance(receipt, (list,tuple)) or len(receipt)!=2:
            core.model_error('Corrupt idempotency receipt.', 'conflict')
        body, response = receipt
        if not isinstance(body, str) or len(body)!=64 or any(c not in '0123456789abcdef' for c in body):
            core.model_error('Corrupt idempotency fingerprint.', 'conflict')
        if not isinstance(response, dict):
            core.model_error('Corrupt idempotency response.', 'conflict')
        fingerprint(core, response)
        receipts[request_id] = deepcopy(receipt)
    expired = value['expired']
    if not isinstance(expired, str) or len(expired)!=16384:
        core.model_error('Corrupt expired request index.', 'conflict')
    try:
        session._expired = bytearray.fromhex(expired)
    except ValueError:
        core.model_error('Corrupt expired request index.', 'conflict')
    session._receipts, session.closed = receipts, value['closed']
    return session


def reopen(value, session_id, core):
    value = checkpoint(restore(value, core))
    value['identity']['session_id'] = core.validate_identifier(session_id)
    value.update(receipts=[], expired=bytearray(8192).hex(), closed=False)
    return restore(value, core)
