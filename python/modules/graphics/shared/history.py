"""Pure graphics history/replay state; the application journals before publishing."""
import base64
import copy
import hashlib
import json
import re
from collections import OrderedDict
from python.kernel.errors import AppError
from .document import decode_pixels, identifier, integer, packed, validate
from .serialization import canonical
from .operations import apply_batch

HISTORY_LIMIT, HISTORY_BYTES, RECEIPTS = 32, 48*1024*1024, 256


def fail(message, code='conflict'):
    raise AppError(code, message)


def fingerprint(value):
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError):
        fail('Graphics request must contain bounded JSON data.', 'invalid_input')
    if len(raw) > 8*1024*1024: fail('Graphics request exceeds 8 MiB.', 'invalid_input')
    return hashlib.sha256(raw).hexdigest()


class Session:
    validate = staticmethod(validate)
    canonical = staticmethod(canonical)
    apply_batch = staticmethod(apply_batch)

    def __init__(self, document, identity):
        fields = {'project_id', 'chat_id', 'session_id', 'document_id'}
        if not isinstance(identity, dict) or set(identity) != fields:
            fail('Complete graphics identity is required.', 'invalid_input')
        self.identity = {k: identifier(v) for k, v in identity.items()}
        self._document = self.validate(document)
        if self.identity['document_id'] != document['id']: fail('Graphics document identity mismatch.')
        self._undo, self._redo, self._receipts = [], [], OrderedDict()
        self._expired = bytearray(8192)
        self.closed = False

    @property
    def document(self):
        return copy.deepcopy(self._document)

    def _positions(self, request_id):
        raw = hashlib.sha256(request_id.encode()).digest()
        return [int.from_bytes(raw[i:i+4], 'big') % (len(self._expired)*8) for i in (0, 4, 8, 12)]

    def _cached(self, identity, request_id, digest):
        if self.closed or identity != self.identity: fail('Closed, foreign or reopened graphics session.')
        identifier(request_id)
        if request_id in self._receipts:
            expected, receipt = self._receipts[request_id]
            if expected != digest: fail('Graphics request ID reused with different data.')
            return copy.deepcopy(receipt)
        if all(self._expired[p//8] & (1 << (p % 8)) for p in self._positions(request_id)):
            fail('Expired graphics request ID; choose a fresh ID.')
        return None

    def _revision(self, expected):
        integer(expected, 0, 2**53-1, 'Revision')
        if expected != self._document['revision']: fail('Graphics revision changed; refresh first.', 'stale_plan')
        if expected == 2**53-1: fail('Graphics revision budget exhausted.', 'unavailable')

    def _remember(self, request_id, digest):
        receipt = dict(request_id=request_id, revision=self._document['revision'])
        self._receipts[request_id] = (digest, receipt)
        if len(self._receipts) > RECEIPTS:
            old, _ = self._receipts.popitem(last=False)
            for p in self._positions(old): self._expired[p//8] |= 1 << (p % 8)
        return copy.deepcopy(receipt)

    def _trim(self):
        while len(self._undo)+len(self._redo) > HISTORY_LIMIT:
            (self._undo if self._undo else self._redo).pop(0)
        sizes = lambda: sum(len(self.canonical(d)) for d in self._undo+self._redo+[self._document])
        while sizes() > HISTORY_BYTES and (self._undo or self._redo):
            (self._undo if self._undo else self._redo).pop(0)

    def transact(self, identity, expected_revision, request_id, operations):
        digest = fingerprint(['batch', expected_revision, operations])
        cached = self._cached(identity, request_id, digest)
        if cached is not None: return cached
        self._revision(expected_revision)
        doc = self.apply_batch(self._document, operations)
        doc['revision'] = expected_revision+1
        self.canonical(doc)
        self._undo.append(self._document)
        self._document, self._redo = doc, []
        self._trim()
        return self._remember(request_id, digest)

    def history(self, identity, expected_revision, request_id, direction):
        if direction not in ('undo', 'redo'): fail('Expected undo or redo.', 'invalid_input')
        digest = fingerprint([direction, expected_revision])
        cached = self._cached(identity, request_id, digest)
        if cached is not None: return cached
        self._revision(expected_revision)
        source, target = (self._undo, self._redo) if direction == 'undo' else (self._redo, self._undo)
        if not source: fail('No graphics history in this direction.', 'unavailable')
        doc = copy.deepcopy(source[-1]); doc['revision'] = expected_revision+1
        self.canonical(doc)
        source.pop(); target.append(self._document); self._document = doc
        self._trim()
        return self._remember(request_id, digest)

    def replace(self, identity, expected_revision, request_id, document):
        """A completed scoped draft enters ordinary history as exactly one edit."""
        digest = fingerprint(['replace', expected_revision, document])
        cached = self._cached(identity, request_id, digest)
        if cached is not None: return cached
        self._revision(expected_revision)
        doc = self.validate(document)
        if doc['id'] != self.identity['document_id']: fail('Foreign replacement document.')
        doc['revision'] = expected_revision+1
        self.canonical(doc)
        self._undo.append(self._document)
        self._document, self._redo = doc, []
        self._trim()
        return self._remember(request_id, digest)

    def checkpoint(self):
        return copy.deepcopy(dict(identity=self.identity, document=self._document, undo=self._undo,
            redo=self._redo, receipts=list(self._receipts.items()), expired=packed(self._expired), closed=self.closed))


def restore(checkpoint, session_class=Session):
    fields = {'identity', 'document', 'undo', 'redo', 'receipts', 'expired', 'closed'}
    if not isinstance(checkpoint, dict) or set(checkpoint) != fields: fail('Invalid graphics checkpoint.')
    result = session_class(checkpoint['document'], checkpoint['identity'])
    if type(checkpoint['closed']) is not bool: fail('Invalid graphics checkpoint state.')
    histories = [checkpoint['undo'], checkpoint['redo']]
    if any(not isinstance(v, list) for v in histories) or sum(map(len, histories)) > HISTORY_LIMIT:
        fail('Invalid graphics history budget.')
    for name in ('undo', 'redo'):
        docs = [result.validate(d) for d in checkpoint[name]]
        if any(d['id'] != result.identity['document_id'] for d in docs): fail('Foreign graphics history.')
        setattr(result, '_'+name, docs)
    if sum(len(result.canonical(d)) for d in result._undo+result._redo+[result._document]) > HISTORY_BYTES:
        fail('Graphics history exceeds its budget.')
    receipts = checkpoint['receipts']
    if not isinstance(receipts, list) or len(receipts) > RECEIPTS: fail('Invalid graphics receipts.')
    for row in receipts:
        if not isinstance(row, (list, tuple)) or len(row) != 2: fail('Invalid graphics receipt row.')
        key, item = row; identifier(key)
        if key in result._receipts or not isinstance(item, (list, tuple)) or len(item) != 2:
            fail('Duplicate or invalid graphics receipt.')
        digest, receipt = item
        if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest): fail('Invalid receipt digest.')
        if not isinstance(receipt, dict) or set(receipt) != {'request_id', 'revision'} or receipt['request_id'] != key:
            fail('Invalid graphics receipt body.')
        integer(receipt['revision'], 1, result._document['revision'], 'Receipt revision')
        result._receipts[key] = (digest, copy.deepcopy(receipt))
    result._expired = bytearray(decode_pixels(checkpoint['expired'], 32, 64))
    result.closed = checkpoint['closed']
    return result
