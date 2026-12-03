"""Reproduce one pinned OS privilege input, never an observer/policy answer."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

from tests.path_links import is_junction
from tests.py.project.observations import CORPUS, ROOT

CAPTURE_ID = 'security-126-symbolic-link-capability'
CAPTURE_SHA256 = '3fe18b4244d8c53f1a53add7caa7f6176754eca3d9f5120515177e22a8f96281'


def _validate(row, record):
    identity = {'id': CAPTURE_ID, 'group': 'security', 'file': CAPTURE_ID + '.json',
                'bytes': 5340, 'sha256': CAPTURE_SHA256, 'LF': 92, 'CRLF': 0}
    manifest = json.loads((CORPUS / 'manifest.json').read_text(encoding='utf-8'))
    if (row != identity or manifest['platform'] != 'nt'
            or [item for item in manifest['cases'] if item['id'] == CAPTURE_ID] != [identity]
            or 'symlink capability is explicit environment observation, not successful policy proof'
            not in manifest['boundaries']):
        raise ValueError('unexpected symlink capture provenance')
    raw = (CORPUS / identity['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != CAPTURE_SHA256 or record != json.loads(raw):
        raise ValueError('changed symlink capture record')
    if record['id'] != CAPTURE_ID or record['input'] != {'kind': 'symlink_capability'}:
        raise ValueError('unexpected symlink capture input')


class _CapturedSymlinkOsView:
    def __init__(self, original, sandbox):
        self._original, self._sandbox, self._calls = original, sandbox, 0

    def __getattr__(self, name):
        return getattr(self._original, name)

    def symlink(self, source, destination, *, target_is_directory=False):
        if self._calls:
            raise ValueError('captured symlink may be attempted only once')
        root = self._sandbox / 'project'
        if (os.fspath(source) != str(root / 'src')
                or os.fspath(destination) != str(root / 'symbolic_link')
                or target_is_directory is not True
                or not (root / 'src').is_dir() or (root / 'src').is_symlink()
                or is_junction(root / 'src') or os.path.lexists(destination)):
            raise ValueError('unexpected captured symlink call or filesystem precondition')
        self._calls += 1
        source_wire = str(self._sandbox) + '\\project\\src'
        destination_wire = str(self._sandbox) + '\\project\\symbolic_link'
        error = OSError('[WinError 1314] Клиент не обладает требуемыми правами: '
                        + repr(source_wire) + ' -> ' + repr(destination_wire))
        error.errno, error.winerror = 22, 1314
        raise error


@contextmanager
def captured_symlink_privilege(row, record, sandbox):
    from tests.py.project import operations
    _validate(row, record)
    sandbox = Path(sandbox).resolve()
    if sandbox == ROOT or ROOT in sandbox.parents:
        raise ValueError('capture requires a disposable project outside the repository')
    with patch.object(operations, 'os', _CapturedSymlinkOsView(operations.os, sandbox)):
        yield
