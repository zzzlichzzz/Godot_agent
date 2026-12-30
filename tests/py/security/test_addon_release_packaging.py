"""Complete tracked platform packages, reproducibility and no overwrite."""
import hashlib
import json
import zipfile

import pytest

from tools import build_addon_release as builder


@pytest.mark.parametrize('platform', ['windows-x86_64', 'linux-x86_64'])
def test_complete_package_is_platform_specific_and_reproducible(tmp_path, monkeypatch, platform):
    root = tmp_path / 'source'
    root.mkdir()
    sidecar = 'editor/native/agent_entry.gd.uid'
    shader_sidecar = 'editor/local.gdshader.uid'
    files = {
        'plugin.cfg': b'[plugin]\nversion="0.8.0"\n',
        'plugin.gd': b'@tool\nextends EditorPlugin\n',
        'plugin.gd.uid': b'uid://d12twb6cb7bxp\n',
        'editor/native/agent_entry.gd': b'@tool\nextends EditorPlugin\n',
        sidecar: b'uid://bat4t8vrjg8cy\n',
        'editor/local.gdshader': b'shader_type canvas_item;\n',
        shader_sidecar: b'uid://c2ywcw22yvhpt\n',
        'editor/native/orphan.gd.uid': b'uid://b34cpa5tx6sjo\n',
        'python/channels/mcp/stdio.py': b'# MCP source\n',
        'contract/mcp_instructions.md': b'## Godot Agent MCP\n',
        'requirements-mcp.txt': b'Flask==3.1.3\n',
        'python/dist/godot_agent_server.exe': b'MZwindows',
        'python/dist/godot_agent_server': b'\x7fELFlinux',
        'editor/native/generated.uid': b'ignored',
        'python/tests/test_private.py': b'ignored',
    }
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    (root / 'editor/native/orphan.gd').write_bytes(b'extends Node\n')  # Not tracked.
    (root / 'private-user-data.txt').write_text('must not ship')
    monkeypatch.setattr(builder, 'ROOT', root)
    monkeypatch.setattr(builder.subprocess, 'check_output', lambda *a, **k: '\0'.join(files).encode())
    first = builder.build(platform, tmp_path / 'first')
    second = builder.build(platform, tmp_path / 'second')
    assert first.read_bytes() == second.read_bytes()
    expected = 'python/dist/godot_agent_server' + ('.exe' if platform.startswith('windows') else '')
    with zipfile.ZipFile(first) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read('release.json'))
        assert manifest['platform'] == platform
        assert [r['path'] for r in manifest['files'] if r['path'].startswith('python/dist/')] == [expected]
        assert all('private' not in n for n in names)
        assert {n for n in names if n.endswith('.uid')} == {
            'addons/godot_agent/' + sidecar, 'addons/godot_agent/' + shader_sidecar}
        for companion in (sidecar, shader_sidecar):
            assert archive.read('addons/godot_agent/' + companion) == files[companion]
        for row in manifest['files']:
            data = archive.read('addons/godot_agent/' + row['path'])
            assert row['size'] == len(data) and row['sha256'] == hashlib.sha256(data).hexdigest()
        assert 'addons/godot_agent/requirements-mcp.txt' in names
        assert archive.read('addons/godot_agent/contract/mcp_instructions.md') == files['contract/mcp_instructions.md']
    with pytest.raises(ValueError, match='overwrite'):
        builder.build(platform, tmp_path / 'first')
    with pytest.raises(ValueError, match='outside'):
        builder.build(platform, root / 'bad-output')
    manual = builder.build(platform, tmp_path / 'first', manual=True)
    assert manual.name == f'godot-agent-v0.8.0-{platform}-manual.zip'
    assert manual.read_bytes() == builder.build(platform, tmp_path / 'second', manual=True).read_bytes()
    with zipfile.ZipFile(manual) as archive:
        uid = 'plugin.gd.uid'
        assert set(archive.namelist()) == names | {'addons/godot_agent/' + uid}
        assert archive.read('addons/godot_agent/' + uid) == files[uid]
        full = json.loads(archive.read('release.json'))
        assert [row for row in full['files'] if row['path'] != uid] == manifest['files']
        assert [row for row in full['files'] if row['path'] == uid] == [dict(
            path=uid, size=len(files[uid]), mode=0o644, sha256=hashlib.sha256(files[uid]).hexdigest())]
        with pytest.raises(ValueError, match='Unsafe'):
            builder.release.manifest(full, platform)  # Never feed the manual package to the updater.
    # Godot caches scripts by path + mtime. Compare actual DOS timestamps after
    # ZIP rounding, including a replacement where only the sidecar changed.
    def script_stamp(package):
        with zipfile.ZipFile(package) as archive:
            return archive.getinfo('addons/godot_agent/' + sidecar[:-4]).date_time

    original = script_stamp(manual)
    assert original != (2026, 1, 1, 0, 0, 0)  # older TEST and RC packages
    (root / sidecar).write_bytes(b'uid://cyv7bxjosjeps\n')
    replaced = script_stamp(builder.build(platform, tmp_path / 'sidecar-only', manual=True))
    assert replaced != original
    (root / sidecar[:-4]).write_bytes(b'@tool\nextends EditorPlugin\n# new panel\n')
    assert script_stamp(builder.build(platform, tmp_path / 'new-script', manual=True)) != replaced
    files.pop(uid)
    with pytest.raises(ValueError, match='UID sidecar for plugin.gd'):
        builder.build(platform, tmp_path / 'missing-root-uid', manual=True)
    for companion in (sidecar, shader_sidecar):
        contents = files.pop(companion)  # A locally generated UID that isn't tracked must not ship.
        with pytest.raises(ValueError, match='UID sidecar for ' + companion[:-4]):
            builder.build(platform, tmp_path / 'missing-uid')
        files[companion] = contents
