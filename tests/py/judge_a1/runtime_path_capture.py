"""Reversible pinned A1 path metadata; no runtime or filesystem emulation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/assistant/judge/reference/A1'
PINS = {
    'manifest.json': 'e25a0d4ab5b8f641c70184ee5ab9c9890d8236d18017d5bbf6a6834e876c6157',
    'catalog.json': '1b1c181cdad448a4587ead8d2eab41585bb08f83a709857b1caca9a4da253aaa',
}
PATH_IDS = (
    'runtime-request', 'runtime-final-pass', 'runtime-final-step-error',
    'runtime-final-log-unavailable', 'runtime-final-log-error',
    'runtime-final-mismatched-scene', 'runtime-final-empty-assertions',
    'runtime-final-duplicate-assertion', 'runtime-final-wrong-op',
    'runtime-final-read-failure', 'runtime-final-shot120001',
    'runtime-log-missing', 'runtime-log-append', 'runtime-log-oversize',
    'runtime-log-truncate', 'runtime-log-deleted', 'runtime-log-wrong_inode',
    'runtime-log-error_cap',
)


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(case):
    documents = {}
    for name, digest in PINS.items():
        raw = (CORPUS / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('changed A1 runtime capture provenance: ' + name)
        documents[name] = json.loads(raw)
    if not isinstance(case, dict) or not isinstance(case.get('id'), str) or \
            case['id'] not in PATH_IDS:
        raise ValueError('unknown A1 runtime metadata capture')
    captured = [row for row in documents['catalog.json']['cases'] if row['id'] == case['id']]
    if len(captured) != 1 or _canonical(case) != _canonical(captured[0]) or \
            case.get('group') != 'runtime' or case.get('operation') not in ('request', 'finalize', 'log'):
        raise ValueError('changed A1 runtime metadata input')
    raw = (CORPUS / 'observations' / (case['id'] + '.json')).read_bytes()
    pin = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
           'LF': raw.count(b'\n'), 'CRLF': raw.count(b'\r\n')}
    if pin != documents['manifest.json']['observations'][case['id']]:
        raise ValueError('changed A1 runtime observation provenance')


def transport_runtime_metadata(case, observation, *, source_separator, target_separator):
    """Translate exactly two declared slots, leaving all payload values intact."""
    _validate(case)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported A1 metadata separator')
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'} or \
            not isinstance(observation['result'], dict):
        raise ValueError('A1 metadata requires a runtime observation')
    result = deepcopy(observation)
    value = result['result']
    if case['operation'] == 'log':
        slots = [(value.get('initial'), 'path', ('user', 'logs', 'godot.log')),
                 (value.get('cursor'), 'path', ('user', 'logs', 'godot.log'))]
    else:
        envelopes = value if case['operation'] == 'request' else value.get('envelopes')
        if not isinstance(envelopes, dict) or set(envelopes) != {'pending', 'public', 'game'}:
            raise ValueError('unexpected A1 runtime envelope carrier')
        pending = envelopes['pending']
        if not isinstance(pending, dict) or type(pending.get('protocol')) is not int or \
                pending['protocol'] != 1 or \
                pending.get('state') != 'bound':
            raise ValueError('unexpected A1 pending carrier')
        slots = [(pending, 'project_root', ('project',)),
                 (pending.get('log_cursor'), 'path', ('user', 'logs', 'godot.log'))]
    for holder, key, parts in slots:
        source = '<sandbox>' + source_separator + source_separator.join(parts)
        if not isinstance(holder, dict) or holder.get(key) != source:
            raise ValueError('unexpected A1 metadata carrier, root or suffix')
        holder[key] = '<sandbox>' + target_separator + target_separator.join(parts)
    return result
