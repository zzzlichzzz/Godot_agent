"""Finite casing transaction path carriers; no state or filesystem adaptation."""
from copy import deepcopy

from tests.py.project.settings_path_capture import _canonical, _validate

PATH_IDS = ('casing-002-commit', 'casing-005-rollback_failure')
RENAMES = (('CaseDir', 'casedir'), ('casedir/InnerDir', 'casedir/INNERDIR'))


def _pairs(separator):
    if separator not in ('/', '\\'):
        raise ValueError('unsupported casing metadata separator')
    return [['<sandbox>'+separator+'project'+separator+path.replace('/', separator)
             for path in pair] for pair in RENAMES]


def _failure(separator):
    pairs = _pairs(separator)
    paths = [tuple(pair) for pair in pairs]
    return dict(error='MoveRecoveryError', message=(
        'Case-only directory casing rollback failed: [Errno 13] synthetic rollback failure. '
        'Files and recovery snapshots retained for manual recovery; paths not restored: '
        f'{pairs[-1][1]!r} -> {pairs[-1][0]!r}; inspect {paths!r}'))


def transport_casing_metadata(row, record, observation, *, source_separator, target_separator):
    _validate(row, record, identities=PATH_IDS, group='casing')
    source, target = _pairs(source_separator), _pairs(target_separator)
    if not isinstance(observation, dict) or set(observation) != {'before', 'result', 'after'} or \
            not isinstance(observation['result'], dict):
        raise ValueError('unexpected casing transaction observation')
    value = observation['result']
    if set(value) != {'middle', 'state', 'renames', 'rollback_succeeded', 'failed_renames', 'failure'}:
        raise ValueError('unexpected casing transaction carrier')
    failed = row['id'] == PATH_IDS[1]
    if _canonical(value['renames']) != _canonical(source) or \
            _canonical(value['failed_renames']) != _canonical(source if failed else []) or \
            _canonical(value['failure']) != _canonical(_failure(source_separator) if failed else None):
        raise ValueError('unexpected casing transaction path metadata')
    result = deepcopy(observation)
    result['result']['renames'] = target
    result['result']['failed_renames'] = deepcopy(target) if failed else []
    result['result']['failure'] = _failure(target_separator) if failed else None
    return result
