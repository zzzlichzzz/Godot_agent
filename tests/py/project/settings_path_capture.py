"""Transport one pinned settings metadata slot, never policy or prepared payload."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/project'
MANIFEST_SHA256 = 'bc440d0b232fa638b4b974d3240076a30080dac0ce55325ec6a3260ad55848ed'
PATH_IDS = (
    'settings-001-full-preview',
    'settings-002-valid-add_input_action',
    'settings-003-valid-add_input_event',
    'settings-004-valid-add_autoload',
    'settings-005-valid-remove_autoload',
    'settings-006-valid-set_main_scene',
    'settings-007-valid-set_layer_name',
    'settings-008-valid-set_display_settings',
    'settings-009-valid-mouse_button',
    'settings-010-valid-joypad_button',
    'settings-011-valid-joypad_motion',
    'settings-089-policy-external-valid-10',
    'settings-092-policy-self-valid-01',
    'settings-093-policy-external-valid-11',
    'settings-094-policy-self-valid-11',
)


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _validate(row, record, *, identities=None, group='settings'):
    identities = PATH_IDS if identities is None else identities
    raw = (CORPUS / 'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError('changed project settings capture manifest')
    if not isinstance(row, dict) or not isinstance(row.get('id'), str) or \
            row['id'] not in identities:
        raise ValueError('unknown project settings metadata capture')
    captured = [item for item in json.loads(raw)['cases'] if item['id'] == row['id']]
    if len(captured) != 1 or _canonical(row) != _canonical(captured[0]) or \
            row.get('group') != group or row.get('file') != row['id'] + '.json':
        raise ValueError('changed project settings capture identity')
    raw = (CORPUS / row['file']).read_bytes()
    pin = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
           'LF': raw.count(b'\n'), 'CRLF': raw.count(b'\r\n')}
    if pin != {key: row[key] for key in pin} or \
            _canonical(record) != _canonical(json.loads(raw)):
        raise ValueError('changed project settings capture record')


def transport_settings_metadata(row, record, observation, *, source_separator, target_separator):
    """Run after genuine observation; change only result.project_file reversibly."""
    _validate(row, record)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported project settings metadata separator')
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'} or \
            not isinstance(observation['result'], dict):
        raise ValueError('settings metadata requires a prepared observation')
    value = observation['result']
    if not isinstance(value.get('normalized'), dict) or \
            value['normalized'].get('action') != 'edit_project_settings' or \
            not isinstance(value.get('prepared'), dict) or \
            value['prepared'].get('kind') != 'project_settings' or \
            value['prepared'].get('target') != 'res://project.godot' or \
            not isinstance(value.get('public'), dict):
        raise ValueError('unexpected project settings metadata carrier')
    parts = ('project', 'project.godot')
    source = '<sandbox>' + source_separator + source_separator.join(parts)
    target = '<sandbox>' + target_separator + target_separator.join(parts)
    if value.get('project_file') != source:
        raise ValueError('unexpected project settings metadata root or suffix')
    result = deepcopy(observation)
    result['result']['project_file'] = target
    return result
