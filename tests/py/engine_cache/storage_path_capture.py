"""Reversible spelling of two pinned storage-result paths; no IO adaptation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3]/'fixtures/corpus/engine-cache'
MANIFEST_SHA256 = '89d8d341a83892975f26d82e1b043d0b0257607784aa64413ffb23f4a5009ef4'
STORAGE_SUFFIXES = {
    'history-001-storage-project': ('project', '.agent_history'),
    'history-004-storage-user': ('user', 'agent_history'),
}


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(record, *, identities=None):
    identities = STORAGE_SUFFIXES if identities is None else identities
    if not isinstance(record, dict) or not isinstance(record.get('id'), str) or \
            record['id'] not in identities:
        raise ValueError('unknown history storage metadata capture')
    raw = (CORPUS/'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError('changed history storage manifest provenance')
    rows = [row for row in json.loads(raw)['cases'] if row['id'] == record['id']]
    if len(rows) != 1 or rows[0]['file'] != f"cases/{record['id']}.json":
        raise ValueError('changed history storage capture identity')
    row = rows[0]
    raw = (CORPUS/row['file']).read_bytes()
    pin = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
               LF=raw.count(b'\n'), CRLF=raw.count(b'\r\n'))
    if pin != {key: row[key] for key in pin} or \
            _canonical(record) != _canonical(json.loads(raw)):
        raise ValueError('changed history storage record provenance')


def transport_storage_metadata(record, observation, *, source_separator, target_separator):
    """Change only result.storage after a genuine call; retain the full assertion."""
    _validate(record)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported history storage metadata separator')
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'} or \
            not isinstance(observation['result'], dict) or \
            set(observation['result']) != {'storage', 'new_chain_id'}:
        raise ValueError('unexpected history storage metadata carrier')
    parts = STORAGE_SUFFIXES[record['id']]
    source = '<sandbox>' + source_separator + source_separator.join(parts)
    if observation['result']['storage'] != source:
        raise ValueError('unexpected history storage metadata root or suffix')
    result = deepcopy(observation)
    result['result']['storage'] = '<sandbox>' + target_separator + target_separator.join(parts)
    return result
