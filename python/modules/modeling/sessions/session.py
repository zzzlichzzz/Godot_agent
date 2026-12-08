"""Pure revision/history/idempotency and isolated proposal state machines.

These objects do not persist anything or grant authority. An application must
durably journal a prepared transition before publishing it (ADR-0113).
"""
from collections import OrderedDict
from copy import deepcopy
from hashlib import sha256
import json

HISTORY_LIMIT, HISTORY_BYTES, RECEIPTS = 32, 64*1024*1024, 256


def _digest_validated(core, doc):
    """Digest an internally owned document that has already passed validate()."""
    return sha256(core.serialize_owned(doc)).hexdigest()


def fingerprint(core, value):
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError):
        core.model_error('Request must contain bounded JSON data.')
    if len(raw) > 8*1024*1024:
        core.model_error('Request exceeds the model budget.')
    return sha256(raw).hexdigest()


class Session:
    """All returned state is detached; prepare on a copy before durable commit."""
    def __init__(self, document, identity, core):
        self._core = core
        required = {'project_id','chat_id','session_id','model_id'}
        if not isinstance(identity, dict) or set(identity)!=required:
            core.model_error('Complete session identity is required.')
        self.identity = {key:core.validate_identifier(value) for key,value in identity.items()}
        self._document = core.validate(document)
        if identity['model_id'] != document['model_id']:
            core.model_error('Model identity mismatch.', 'conflict')
        self._undo, self._redo = [], []
        self._receipts = OrderedDict()
        self._expired = bytearray(8192)  # bounded no-false-negative tombstones
        self.closed = False

    @property
    def document(self):
        return deepcopy(self._document)

    def _check(self, identity):
        if self.closed or identity != self.identity:
            self._core.model_error('Closed, foreign or reopened modeling session.', 'conflict')

    def _positions(self, request_id):
        raw = sha256(request_id.encode()).digest()
        return [int.from_bytes(raw[i:i+4], 'big') % (len(self._expired)*8) for i in (0,4,8,12)]

    def _cached(self, request_id, body_digest):
        self._core.validate_identifier(request_id)
        if request_id in self._receipts:
            expected, receipt = self._receipts[request_id]
            if expected != body_digest:
                self._core.model_error('Request ID was already used with different data.', 'conflict')
            return deepcopy(receipt)
        if all(self._expired[p//8] & (1 << (p%8)) for p in self._positions(request_id)):
            self._core.model_error('Request ID expired or collides with an expired ID; use a fresh ID.', 'conflict')
        return None

    def _revision(self, expected):
        self._core.validate_integer(expected)
        if expected != self._document['revision']:
            self._core.model_error('Stale document revision; read the latest model and rebuild the operation.', 'stale_plan')

    def _remember(self, request_id, body_digest, receipt):
        self._receipts[request_id] = (body_digest, deepcopy(receipt))
        if len(self._receipts) > RECEIPTS:
            old, _ = self._receipts.popitem(last=False)
            for p in self._positions(old):
                self._expired[p//8] |= 1 << (p%8)
        return deepcopy(receipt)

    def _trim(self):
        while len(self._undo)+len(self._redo) > HISTORY_LIMIT:
            (self._undo if self._undo else self._redo).pop(0)
        sizes = lambda: sum(len(self._core.serialize_owned(d)) for d in self._undo+self._redo+[self._document])
        while sizes() > HISTORY_BYTES and (self._undo or self._redo):
            (self._undo if self._undo else self._redo).pop(0)

    def transact(self, identity, expected_revision, request_id, operations):
        self._check(identity)
        body = fingerprint(self._core, ['batch', expected_revision, operations])
        cached = self._cached(request_id, body)
        if cached is not None:
            return cached
        self._revision(expected_revision)
        document, receipt = self._core.transition(self._document, operations, request_id)
        self._core.serialize_owned(document)
        self._undo.append(self._document)
        self._document, self._redo = document, []
        self._trim()
        return self._remember(request_id, body, receipt)

    def history(self, identity, expected_revision, request_id, direction):
        self._check(identity)
        if direction not in ('undo','redo'):
            self._core.model_error('History direction must be undo or redo.')
        body = fingerprint(self._core, [direction, expected_revision])
        cached = self._cached(request_id, body)
        if cached is not None:
            return cached
        self._revision(expected_revision)
        source, target = (self._undo,self._redo) if direction=='undo' else (self._redo,self._undo)
        if not source:
            self._core.model_error('No history entry in the requested direction.', 'unavailable')
        document = deepcopy(source[-1])
        document['revision'] = self._document['revision']+1
        self._core.validate_integer(document['revision'])
        self._core.serialize_owned(document)
        source.pop()
        target.append(self._document)
        self._document = document
        return self._remember(request_id, body, dict(revision=document['revision'], request_id=request_id,
                                                     direction=direction))

    def fork(self, identity, draft_id):
        self._check(identity)
        return Draft(self._document, self.identity, draft_id, self._core)

    def accept(self, identity, expected_revision, request_id, draft):
        self._check(identity)
        if not isinstance(draft, Draft):
            self._core.model_error('Expected an isolated modeling draft.')
        body = fingerprint(self._core, ['accept', expected_revision, draft.draft_id,
                                        _digest_validated(self._core, draft._document)])
        cached = self._cached(request_id, body)
        if cached is not None:
            return cached
        self._revision(expected_revision)
        if (draft.closed or draft.owner_identity != identity
                or draft.base_digest != _digest_validated(self._core, self._document)):
            self._core.model_error('Proposal no longer matches this session and base revision.', 'conflict')
        document = draft.document
        document['revision'] = self._document['revision']+1
        self._core.validate_integer(document['revision'])
        self._core.serialize_owned(document)
        self._undo.append(self._document)
        self._document, self._redo = document, []
        self._trim()
        draft.closed = True
        return self._remember(request_id, body, dict(revision=document['revision'], request_id=request_id,
                                                     accepted_draft=draft.draft_id))


class Draft(Session):
    def __init__(self, document, identity, draft_id, core):
        super().__init__(document, identity, core)
        self.draft_id = core.validate_identifier(draft_id)
        self.owner_identity = dict(self.identity)
        self.identity = dict(self.identity, draft_id=self.draft_id)
        self._base_document = deepcopy(self._document)
        self.base_digest = _digest_validated(core, self._document)

    def reject(self, identity):
        self._check(identity)
        self.closed = True

    def fork(self, identity, draft_id):
        self._core.model_error('A proposal cannot create nested proposals.', 'denied')

    def accept(self, identity, expected_revision, request_id, draft):
        self._core.model_error('Accept proposals only into their working session.', 'denied')
