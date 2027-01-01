"""Independent updater contract using isolated physical deployments only."""
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from python.modules.deployment.updates import app
from python.formats import addon_release as domain
from python.substrate.deployment.update_store import UpdateStore


@pytest.fixture
def deployment(tmp_path):
    project = tmp_path / 'game'
    addon = project / 'addons' / 'Renamed agent'
    addon.mkdir(parents=True)
    (addon / 'editor/native').mkdir(parents=True)
    (addon / 'editor/native/agent_entry.gd.uid').write_bytes(b'uid://installed\n')
    (project / 'project.godot').write_text('[application]\nconfig/name="update test"\n')
    (addon / 'plugin.cfg').write_text('[plugin]\nversion="0.1.0"\nscript="editor/native/agent_entry.gd"\n')
    (addon / 'README.md').write_bytes(b'old\r\n')
    (addon / 'user-custom.txt').write_bytes(b'keep me')
    job = tmp_path / 'external-state' / 'job'
    files = {'plugin.cfg': b'[plugin]\nversion="0.8.0"\nscript="editor/native/agent_entry.gd"\n',
             'plugin.gd': b'@tool\nextends EditorPlugin\n',
             'editor/native/agent_entry.gd': b'@tool\nextends EditorPlugin\n',
             'editor/native/agent_entry.gd.uid': b'uid://release\n',
             'python/channels/mcp/stdio.py': b'# stdio\n', 'requirements-mcp.txt': b'# bundled\n',
             'python/dist/godot_agent_server.exe': b'MZtest', 'README.md': b'new\r\n'}
    manifest = {'schema': 1, 'version': '0.8.0', 'platform': 'windows-x86_64', 'files': [
        {'path': k, 'size': len(v), 'sha256': hashlib.sha256(v).hexdigest(), 'mode': 0o644} for k, v in files.items()]}

    def bundle(change=None, extra=None):
        data = copy.deepcopy(manifest)
        if change:
            change(data)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('release.json', json.dumps(data))
            for name, content in files.items():
                archive.writestr(domain.PREFIX + name, content)
            if extra:
                archive.writestr(*extra)
        path = tmp_path / 'release.zip'
        path.write_bytes(stream.getvalue())
        return path, hashlib.sha256(stream.getvalue()).hexdigest()

    return addon, UpdateStore(addon, job, domain), bundle


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def prepared(deployment):
    addon, store, bundle = deployment
    archive, sha = bundle()
    result = app.prepare(store, archive, sha, 'windows-x86_64')
    return addon, store, result['digest']


def test_preview_approval_replay_rollback_and_preservation(deployment):
    addon, store, bundle = deployment
    before = tree(addon)
    addon, store, digest = prepared(deployment)
    assert tree(addon) == before
    for approval in (False, 'true', 1):
        with pytest.raises(ValueError):
            app.apply(store, digest, approval)
    with pytest.raises(ValueError):
        app.apply(store, '0' * 64, True)
    assert tree(addon) == before and store.load('journal.json') is None
    assert app.apply(store, digest, True)['ok']
    assert (addon / 'README.md').read_bytes() == b'new\r\n'
    assert (addon / 'user-custom.txt').read_bytes() == b'keep me'
    with pytest.raises(ValueError):
        app.apply(store, digest, True)
    assert app.rollback(store, digest, True)['ok'] and tree(addon) == before


def test_same_version_package_is_compared_by_bytes_and_rollback_restores_uid(deployment):
    addon, store, _ = deployment
    installed = b'[plugin]\nversion="0.8.0"\nscript="editor/native/agent_entry.gd"\n'
    (addon / 'plugin.cfg').write_bytes(installed)
    before = tree(addon)
    addon, store, digest = prepared(deployment)
    plan = store.load('plan.json')
    uid_change = next(row for row in plan['files']
                      if row['path'] == 'editor/native/agent_entry.gd.uid')
    assert plan['version'] == '0.8.0' and (addon / 'plugin.cfg').read_bytes() == installed
    assert uid_change['before']['sha256'] != uid_change['after']['sha256']
    assert app.apply(store, digest, True)['ok']
    assert (addon / 'editor/native/agent_entry.gd.uid').read_bytes() == b'uid://release\n'
    assert app.rollback(store, digest, True)['ok'] and tree(addon) == before


def test_interrupted_apply_can_be_rolled_back_after_process_restart(deployment):
    addon, store, digest = prepared(deployment)
    before = tree(addon)
    code = '''
import os
import sys
from pathlib import Path
from python.formats import addon_release as domain
from python.modules.deployment.updates import app
from python.substrate.deployment.update_store import UpdateStore

store = UpdateStore(Path(sys.argv[1]), Path(sys.argv[2]), domain)
replace = store.replace
def stop_after_first_effect(name):
    replace(name)
    os._exit(73)
store.replace = stop_after_first_effect
app.apply(store, sys.argv[3], True)
raise SystemExit('fault injection missed')
'''
    repo = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [sys.executable, '-B', '-c', code, str(addon), str(store.job), digest],
        cwd=repo, capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 73, result.stderr
    journal = store.load('journal.json')
    assert journal['state'] == 'applying' and journal['pending']

    restarted_store = UpdateStore(addon, store.job, domain)
    assert app.rollback(restarted_store, digest, True)['ok']
    assert tree(addon) == before


def test_archive_checksum_mismatch_is_rejected_before_staging(deployment):
    addon, store, bundle = deployment
    before = tree(addon)
    archive, expected = bundle()
    archive.write_bytes(archive.read_bytes() + b'corrupt')

    with pytest.raises(ValueError, match='checksum/size mismatch'):
        app.prepare(store, archive, expected, 'windows-x86_64')
    assert tree(addon) == before
    assert store.load('plan.json') is None
    assert not (store.job / 'stage').exists()


@pytest.mark.parametrize('name', ['../outside', 'editor/../../outside', 'editor\\outside',
                                  'editor/CON.txt', 'editor/thing. ', '/absolute', '.git/config'])
def test_unsafe_paths(name):
    with pytest.raises(ValueError):
        domain.relative(name)


@pytest.mark.parametrize('extra', [('../outside.txt', b'no'), ('unlisted.txt', b'no'),
                                  (domain.PREFIX + 'editor/../outside.txt', b'no')])
def test_entire_archive_rejected_before_deployment_write(deployment, extra):
    addon, store, bundle = deployment
    before = tree(addon)
    archive, sha = bundle(extra=extra)
    with pytest.raises(ValueError):
        app.prepare(store, archive, sha, 'windows-x86_64')
    assert tree(addon) == before


def test_stale_project_and_foreign_rollback_refused(deployment):
    addon, store, digest = prepared(deployment)
    (addon / 'README.md').write_bytes(b'foreign')
    before = tree(addon)
    with pytest.raises(ValueError):
        app.apply(store, digest, True)
    assert tree(addon) == before


def test_failure_after_first_effect_compensates(deployment, monkeypatch):
    addon, store, bundle = deployment
    before = tree(addon)
    addon, store, digest = prepared(deployment)
    replace, count = store.replace, []

    def fail(name):
        count.append(name)
        if len(count) == 2:
            raise OSError('injected failure')
        assert store.load('journal.json')['pending'] == name
        replace(name)

    monkeypatch.setattr(store, 'replace', fail)
    with pytest.raises(OSError):
        app.apply(store, digest, True)
    assert tree(addon) == before and store.load('journal.json')['state'] == 'rolled_back'


def test_foreign_change_not_overwritten_by_rollback(deployment):
    addon, store, digest = prepared(deployment)
    app.apply(store, digest, True)
    (addon / 'README.md').write_bytes(b'foreign after update')
    before = tree(addon)
    with pytest.raises(ValueError, match='conflict'):
        app.rollback(store, digest, True)
    assert tree(addon) == before


def test_tampered_stage_refused(deployment):
    addon, store, digest = prepared(deployment)
    before = tree(addon)
    store.path('README.md', 'stage').write_bytes(b'tampered')
    with pytest.raises(ValueError):
        app.apply(store, digest, True)
    assert tree(addon) == before
