"""Apply the actual complete archive on its native platform, never run payload."""
import hashlib
import json
import os
import shutil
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


def seed_supported_addon(addon, version, platform):
    server = 'python/dist/godot_agent_server' + ('.exe' if platform.startswith('windows') else '')
    files = {
        'plugin.cfg': f'[plugin]\nversion="{version}"\nscript="editor/native/agent_entry.gd"\n'.encode(),
        'plugin.gd': b'@tool\nextends EditorPlugin\n# previous package\n',
        'plugin.gd.uid': b'uid://d12twb6cb7bxp\n',
        'editor/native/agent_entry.gd': b'@tool\nextends EditorPlugin\n# previous package\n',
        'editor/native/agent_entry.gd.uid': b'uid://bat4t8vrjg8cy\n',
        server: b'MZ previous server' if platform.startswith('windows') else b'\x7fELF previous server',
    }
    for name, data in files.items():
        target = addon / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return files


@pytest.mark.parametrize('previous_version', ['0.12.1', '0.12.2'])
def test_complete_native_archive_previews_applies_and_rolls_back(tmp_path, previous_version):
    assert sys.platform in ('win32', 'linux')
    platform = 'windows-x86_64' if os.name == 'nt' else 'linux-x86_64'
    archive = builder.build(platform, tmp_path / 'packages')
    with zipfile.ZipFile(archive) as bundle:
        manifest = policy.manifest(json.loads(bundle.read('release.json')), platform)
    assert app.is_newer(manifest['version'], previous_version)
    project = tmp_path / 'game'
    addon = project / 'addons' / 'Renamed agent with spaces'
    addon.mkdir(parents=True)
    (project / 'project.godot').write_text('[application]\nconfig/name="release probe"\n')
    previous = seed_supported_addon(addon, previous_version, platform)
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
    assert (addon / 'plugin.gd.uid').read_bytes() == previous['plugin.gd.uid']
    assert (addon / 'user-custom.txt').read_bytes() == b'keep user bytes\r\n'
    assert app.rollback(store, prepared['digest'], True)['ok']
    assert snapshot(project) == before


@pytest.mark.parametrize('previous_version', ['0.12.1', '0.12.2'])
def test_manual_package_replaces_supported_install_and_restores_backup(tmp_path, previous_version):
    assert sys.platform in ('win32', 'linux')
    platform = 'windows-x86_64' if os.name == 'nt' else 'linux-x86_64'
    archive = builder.build(platform, tmp_path / 'manual-package', manual=True)
    with zipfile.ZipFile(archive) as bundle:
        manifest = policy.manifest(json.loads(bundle.read('release.json')), platform, manual=True)
        assert app.is_newer(manifest['version'], previous_version)
        with pytest.raises(ValueError, match='Unsafe'):
            policy.manifest(manifest, platform)

        project = tmp_path / 'manual-game'
        addon = project / 'addons' / 'godot_agent'
        addon.mkdir(parents=True)
        (project / 'project.godot').write_text('[application]\nconfig/name="manual release probe"\n')
        (project / 'user-project.txt').write_bytes(b'keep outside addon\r\n')
        previous = seed_supported_addon(addon, previous_version, platform)
        before = snapshot(project)
        backup = tmp_path / 'addon-backup-outside-project'
        shutil.copytree(addon, backup)

        shutil.rmtree(addon)
        staged = tmp_path / 'extracted-manual-package'
        for row in manifest['files']:
            name = policy.PREFIX + row['path']
            target = staged / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(name))
        shutil.copytree(staged / 'addons' / 'godot_agent', addon)
        (addon / 'plugin.gd.uid').write_bytes(previous['plugin.gd.uid'])

        expected_paths = {row['path'] for row in manifest['files']}
        actual_paths = {path.relative_to(addon).as_posix() for path in addon.rglob('*') if path.is_file()}
        assert actual_paths == expected_paths
        for row in manifest['files']:
            data = (addon / row['path']).read_bytes()
            if row['path'] == 'plugin.gd.uid':
                assert data == previous['plugin.gd.uid']
            else:
                assert hashlib.sha256(data).hexdigest() == row['sha256']
        assert (project / 'user-project.txt').read_bytes() == b'keep outside addon\r\n'

    shutil.rmtree(addon)
    shutil.copytree(backup, addon)
    assert snapshot(project) == before
