"""Two pinned case-only physical inputs, plus reversible absolute metadata."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from . import read_operations
from .observations import ROOT, HarnessInvocationError, snapshot
from .refactor_path_capture import _canonical, _groups, _validate
from tests.py.project.security_input_capture import _physical_aliases

ALIASES = {
    'file_refactor-case-only': (('scripts/Player.gd', 'scripts/player.gd'),),
    'file_refactor-directory-case': (('Scripts', 'scripts'),),
}
# Requested resource destination and physical same-object destination are distinct.
FILES = {
    'file_refactor-case-only': (
        ('move_file', 'scripts/player.gd', 'scripts/Player.gd', 'scripts/player.gd'),
        ('patch_file', 'scene.tscn', None, None),
        ('patch_file', 'scripts/reference.gd', None, None)),
    'file_refactor-directory-case': tuple(
        ('move_file', 'scripts/'+name, 'Scripts/'+name, 'scripts/'+name)
        for name in ('helper.gd', 'player.gd', 'reference.gd')) +
        (('patch_file', 'scene.tscn', None, None),),
}


@contextmanager
def captured_case_identity(case, sandbox):
    _validate(case, identities=ALIASES)
    sandbox = Path(sandbox).resolve()
    if sandbox.exists() or sandbox.is_relative_to(ROOT) or ROOT.is_relative_to(sandbox):
        raise ValueError('A2 identity capture requires a fresh external sandbox')
    fixed, genuine, calls, trace = deepcopy(case), read_operations.run, [], []

    def run(module, project, addon, observed):
        if calls or Path(project) != sandbox/'project' or Path(addon) != sandbox/'project/addons/godot_agent' or \
                _canonical(observed) != _canonical(fixed):
            raise HarnessInvocationError('unexpected A2 physical identity invocation')
        calls.append(True)
        baseline = snapshot(project)
        try:
            with _physical_aliases(project, ALIASES[case['id']], trace):
                old, new = (project/fixed[key].removeprefix('res://') for key in ('old', 'new'))
                if not new.samefile(old) or new.resolve() != old.resolve():
                    raise HarnessInvocationError('A2 case-only physical identity not established')
                return genuine(module, project, addon, observed)
        finally:
            if snapshot(project) != baseline:
                raise HarnessInvocationError('A2 case-only capture changed the fixture')

    with patch.object(read_operations, 'run', run):
        yield trace
    if len(calls) != 1:
        raise HarnessInvocationError('A2 physical identity invocation missing')


def transport_case_metadata(case, observation, *, source_separator, target_separator):
    _validate(case, identities=ALIASES)
    if source_separator not in ('/', '\\') or target_separator not in ('/', '\\'):
        raise ValueError('unsupported A2 case-only metadata separator')
    result = deepcopy(observation)
    for files in _groups(case, result):
        specifications = FILES[case['id']]
        if not isinstance(files, list) or len(files) != len(specifications):
            raise ValueError('unexpected A2 case-only file carriers')
        for item, (action, relative, requested, physical) in zip(files, specifications):
            if not isinstance(item, dict) or item.get('action') != action or item.get('path') != 'res://'+relative:
                raise ValueError('unexpected A2 case-only resource carrier')
            if requested is None and ('dest' in item or 'dest_absolute' in item) or \
                    requested is not None and item.get('dest') != 'res://'+requested:
                raise ValueError('unexpected A2 case-only destination carrier')
            slots = [('absolute', relative)] + ([('dest_absolute', physical)] if physical else [])
            for slot, suffix in slots:
                parts = ('project', *suffix.split('/'))
                source = '<sandbox>'+source_separator+source_separator.join(parts)
                if item.get(slot) != source:
                    raise ValueError('unexpected A2 case-only physical metadata')
                item[slot] = '<sandbox>'+target_separator+target_separator.join(parts)
    return result
