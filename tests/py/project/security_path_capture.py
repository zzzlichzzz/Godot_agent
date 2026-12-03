"""Reversible pinned security metadata spelling; never rewrite access results."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/project'
MANIFEST_SHA256 = 'bc440d0b232fa638b4b974d3240076a30080dac0ce55325ec6a3260ad55848ed'
_GROUPS = (
    (1, 'project', 'project/src/public.gd'),
    (13, 'canonical', 'project/src/public.gd'),
    (25, 'settings', 'project/project.godot'),
    (37, 'history', 'project/.agent_history/private.gd'),
    (49, 'addon', 'project/Addons/other/tool.gd'),
    (61, 'agent', 'project/Addons/RenamedWrapper/core/agent.gd'),
    (73, 'wrapper-prefix', 'project/Addons/RenamedWrapperExtra/extra.gd'),
)
PATH_SUFFIXES = {
    f'security-{start + trust_index * 4 + flag_index:03d}-{group}-{trust}-{bits}': suffix
    for start, group, suffix in _GROUPS
    for trust_index, trust in enumerate(('valid', 'none', 'invalid'))
    for flag_index, bits in enumerate(('00', '10', '01', '11'))
}
PATH_SUFFIXES.update({
    'security-097-root': 'project',
    'security-098-empty': 'project',
    'security-101-nul': 'project/src/\x00bad.gd',
    'security-102-mixed-case': 'project/src/public.gd',
    'security-103-backslashes': 'project/src/public.gd',
    'security-104-unicode': 'project/src/Юникод/игрок.gd',
    'security-105-missing': 'project/src/missing.gd',
    'security-106-absolute-inside': 'project/src/public.gd',
    'security-110-normalized-history': 'project/.agent_history/private.gd',
    'security-111-normalized-addon': 'project/Addons/other/tool.gd',
    **{f'security-{118 + i:03d}-addon-junction-{bits}': 'project/Addons/other/tool.gd'
       for i, bits in enumerate(('00', '10', '01', '11'))},
    **{f'security-{122 + i:03d}-agent-junction-{bits}': 'project/Addons/RenamedWrapper/core/agent.gd'
       for i, bits in enumerate(('00', '10', '01', '11'))},
})
CLASSIFICATION_IDS = frozenset(PATH_SUFFIXES) - {'security-098-empty', 'security-101-nul'}
RESOLVE_IDS = frozenset(key for key, suffix in PATH_SUFFIXES.items()
                        if suffix != 'project/.agent_history/private.gd')


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(row, record):
    raw = (CORPUS / 'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError('changed project security capture manifest')
    if not isinstance(row, dict) or not isinstance(row.get('id'), str) or \
            row['id'] not in PATH_SUFFIXES:
        raise ValueError('unknown project security metadata capture')
    captured = [item for item in json.loads(raw)['cases'] if item['id'] == row['id']]
    if len(captured) != 1 or _canonical(row) != _canonical(captured[0]) or \
            row.get('group') != 'security' or row.get('file') != row['id'] + '.json':
        raise ValueError('changed project security capture identity')
    raw = (CORPUS / row['file']).read_bytes()
    pin = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
           'LF': raw.count(b'\n'), 'CRLF': raw.count(b'\r\n')}
    if pin != {key: row[key] for key in pin} or \
            _canonical(record) != _canonical(json.loads(raw)):
        raise ValueError('changed project security capture record')


def _validate_carriers(value, identifier):
    classified = value.get('classification')
    if not isinstance(classified, dict) or \
            not {'classification', 'read', 'write', 'reference', 'resolve', 'policy_read'} <= value.keys() or \
            any(type(value[key]) is not bool for key in ('read', 'write', 'reference')) or \
            any(not isinstance(classified.get(key), str) for key in ('path', 'absolute_path', 'kind')) or \
            any(type(classified.get(key)) is not bool for key in
                ('in_project', 'is_addon', 'is_agent', 'is_history', 'is_project_settings')) or \
            'error' not in classified or \
            not (classified['error'] is None or isinstance(classified['error'], str)):
        raise ValueError('unexpected project security metadata carrier')
    if identifier not in CLASSIFICATION_IDS and classified['absolute_path'] != '':
        raise ValueError('unexpected invalid-path classification metadata')
    if identifier not in RESOLVE_IDS:
        error = value['resolve']
        if not isinstance(error, dict) or \
                any(not isinstance(error.get(key), str) for key in ('error', 'message')):
            raise ValueError('unexpected history resolve error carrier')


def transport_security_metadata(row, record, observation, *, source_separator, target_separator):
    """Run after genuine classify/resolve/read; change only declared absolute slots."""
    _validate(row, record)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported project security metadata separator')
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'} or \
            not isinstance(observation['result'], dict):
        raise ValueError('security metadata requires a path observation')
    value = observation['result']
    identifier = row['id']
    _validate_carriers(value, identifier)
    parts = PATH_SUFFIXES[identifier].split('/')
    source = '<sandbox>' + source_separator + source_separator.join(parts)
    target = '<sandbox>' + target_separator + target_separator.join(parts)
    if identifier in CLASSIFICATION_IDS and value['classification'].get('absolute_path') != source:
        raise ValueError('unexpected classification metadata root or suffix')
    if identifier in RESOLVE_IDS and value.get('resolve') != source:
        raise ValueError('unexpected resolve metadata root or suffix')
    result = deepcopy(observation)
    if identifier in CLASSIFICATION_IDS:
        result['result']['classification']['absolute_path'] = target
    if identifier in RESOLVE_IDS:
        result['result']['resolve'] = target
    return result
