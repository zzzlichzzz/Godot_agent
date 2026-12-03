"""Pinned physical aliases and one legacy OS input; never replace policy results."""
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
from unittest.mock import patch

from tests.py.project import operations
from tests.py.project.observations import expand, snapshot
from tests.py.project.security_path_capture import _canonical, _validate


ALIASES = {
    f'security-{start + trust_index * 4 + flag_index:03d}-{group}-{trust}-{bits}': pairs
    for start, group, pairs in (
        (25, 'settings', (('PROJECT.GODOT', 'project.godot'),)),
        (37, 'history', (('.AGENT_HISTORY', '.agent_history'),)),
    )
    for trust_index, trust in enumerate(('valid', 'none', 'invalid'))
    for flag_index, bits in enumerate(('00', '10', '01', '11'))
}
ALIASES.update({
    'security-102-mixed-case': (('SRC', 'src'), ('src/PUBLIC.GD', 'src/public.gd')),
    'security-110-normalized-history': (('.AgEnT_HiStOrY', '.agent_history'),),
    'security-111-normalized-addon': (('ADDONS', 'Addons'),),
})
NUL_ID = 'security-101-nul'
CAPTURE_IDS = frozenset(ALIASES) | {NUL_ID}
REPOSITORY = Path(__file__).resolve().parents[3]


class _NulPath:
    def __init__(self, genuine, expected):
        self.genuine, self.expected, self.calls = genuine, expected, 0

    def __getattr__(self, name):
        return getattr(self.genuine, name)

    def realpath(self, value, *args, **kwargs):
        if '\x00' not in os.fsdecode(value):
            return self.genuine.realpath(value, *args, **kwargs)
        if type(value) is not str or value != self.expected or args or kwargs or self.calls:
            raise ValueError('unexpected captured legacy NUL path call')
        self.calls += 1
        return self.genuine.normpath(value)


class _OSView:
    def __init__(self, genuine, path):
        self.genuine, self.path = genuine, path

    def __getattr__(self, name):
        return getattr(self.genuine, name)


@contextmanager
def _physical_aliases(root, pairs, trace):
    created = []
    for alias_text, target_text in pairs:
        alias, target = root / alias_text, root / target_text
        if not target.exists() or target.is_symlink() or not target.resolve().is_relative_to(root):
            raise ValueError('missing or foreign security capture alias target')
        if alias.exists() or alias.is_symlink():
            if not alias.exists() or not alias.samefile(target) or alias.resolve() != target.resolve():
                raise ValueError('conflicting security capture alias')
    try:
        for alias_text, target_text in pairs:
            alias, target = root / alias_text, root / target_text
            if alias.exists():
                trace.append({'alias': alias_text, 'status': 'existing'})
                continue
            relative = os.path.relpath(target, alias.parent)
            alias.symlink_to(relative, target_is_directory=target.is_dir())
            identity = alias.lstat()
            created.append((alias, target, identity.st_dev, identity.st_ino))
            if not alias.samefile(target) or alias.resolve() != target.resolve():
                raise ValueError('security capture alias identity not established')
            trace.append({'alias': alias_text, 'status': 'created'})
        yield
    finally:
        conflicts = []
        for alias, target, device, inode in reversed(created):
            try:
                identity = alias.lstat()
                if not alias.is_symlink() or (identity.st_dev, identity.st_ino) != (device, inode) or \
                        not alias.samefile(target):
                    conflicts.append(ValueError('foreign alias identity'))
                    continue
                alias.unlink()
            except OSError as error:
                conflicts.append(error)
        if conflicts:
            raise ValueError('security capture alias changed before cleanup') from conflicts[0]


@contextmanager
def captured_security_inputs(row, record, sandbox):
    """Prepare declared OS inputs only during one genuine read-only operation."""
    _validate(row, record)
    identifier = row['id']
    if identifier not in CAPTURE_IDS:
        raise ValueError('unknown security input capture')
    sandbox = Path(sandbox).resolve()
    if sandbox.exists() or sandbox.is_relative_to(REPOSITORY) or REPOSITORY.is_relative_to(sandbox):
        raise ValueError('security capture requires a fresh owned external sandbox')
    fixed_input = deepcopy(record['input'])
    fixed_pairs = tuple(ALIASES.get(identifier, ()))
    genuine, calls = operations.run_operation, 0
    trace = {'aliases': [], 'nul_calls': 0}

    def invoke(modules, case, root, observed_sandbox):
        nonlocal calls
        if calls or Path(observed_sandbox).resolve() != sandbox or Path(root).resolve() != sandbox / 'project' or \
                _canonical(case) != _canonical(expand(fixed_input, sandbox, root)):
            raise ValueError('unexpected security capture operation')
        calls += 1
        baseline = snapshot(sandbox)
        try:
            with _physical_aliases(root, fixed_pairs, trace['aliases']):
                if identifier == NUL_ID:
                    tools = modules['project_tools']
                    expected = os.path.join(str(root), 'src/\x00bad.gd')
                    path = _NulPath(tools.os.path, expected)
                    with patch.object(tools, 'os', _OSView(tools.os, path)):
                        result = genuine(modules, case, root, observed_sandbox)
                    if path.calls != 1:
                        raise ValueError('captured legacy NUL path call missing')
                    trace['nul_calls'] = path.calls
                    return result
                return genuine(modules, case, root, observed_sandbox)
        finally:
            if snapshot(sandbox) != baseline:
                raise ValueError('security capture did not restore exact fixture snapshot')

    with patch.object(operations, 'run_operation', invoke):
        yield trace
    if calls != 1:
        raise ValueError('security capture operation missing')
