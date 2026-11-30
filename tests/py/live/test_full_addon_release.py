"""Apply the actual complete archive on its native platform, never run payload."""
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile

import pytest

from python.formats import addon_release as policy
from python.modules.deployment.updates import app
from python.substrate.deployment.update_store import UpdateStore
from tools import build_addon_release as builder

pytestmark = pytest.mark.needs_live


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def test_complete_native_archive_previews_applies_and_rolls_back(tmp_path):
    assert sys.platform in ('win32', 'linux')
    platform = 'windows-x86_64' if os.name == 'nt' else 'linux-x86_64'
    archive = builder.build(platform, tmp_path / 'packages')
    with zipfile.ZipFile(archive) as bundle:
        manifest = policy.manifest(json.loads(bundle.read('release.json')), platform)
    project = tmp_path / 'game'
    addon = project / 'addons' / 'Renamed agent with spaces'
    addon.mkdir(parents=True)
    (project / 'project.godot').write_text('[application]\nconfig/name="release probe"\n')
    (addon / 'plugin.cfg').write_text(
        '[plugin]\nversion="0.7.0"\nscript="editor/native/agent_entry.gd"\n')
    (addon / 'user-custom.txt').write_bytes(b'keep user bytes\r\n')
    before = snapshot(project)
    store = UpdateStore(addon, tmp_path / 'external-job', policy)
    prepared = app.prepare(store, archive, hashlib.sha256(archive.read_bytes()).hexdigest(), platform)
    assert snapshot(project) == before
    for row in manifest['files']:
        identity = store.staged_identity(row['path'])
        assert identity == {key: row[key] for key in ('sha256', 'size', 'mode')}
    assert app.apply(store, prepared['digest'], True)['ok']
    for row in manifest['files']:
        assert hashlib.sha256((addon / row['path']).read_bytes()).hexdigest() == row['sha256']
        if os.name != 'nt':
            assert (addon / row['path']).stat().st_mode & 0o777 == row['mode']
    assert (addon / 'user-custom.txt').read_bytes() == b'keep user bytes\r\n'
    assert app.rollback(store, prepared['digest'], True)['ok']
    assert snapshot(project) == before
