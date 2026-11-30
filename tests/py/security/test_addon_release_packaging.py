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
    files = {
        'plugin.cfg': b'[plugin]\nversion="0.8.0"\n',
        'plugin.gd': b'@tool\nextends EditorPlugin\n',
        'editor/native/agent_entry.gd': b'@tool\nextends EditorPlugin\n',
        'python/channels/mcp/stdio.py': b'# MCP source\n',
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
        assert all('private' not in n and not n.endswith('.uid') for n in names)
        for row in manifest['files']:
            data = archive.read('addons/godot_agent/' + row['path'])
            assert row['size'] == len(data) and row['sha256'] == hashlib.sha256(data).hexdigest()
        assert 'addons/godot_agent/requirements-mcp.txt' in names
    with pytest.raises(ValueError, match='overwrite'):
        builder.build(platform, tmp_path / 'first')
    with pytest.raises(ValueError, match='outside'):
        builder.build(platform, root / 'bad-output')
