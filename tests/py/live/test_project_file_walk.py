"""Godot path checks on a running reader, including an ancestor replaced between reads."""
from base64 import b64decode
from contextlib import closing
import errno
import os

import pytest

from python.substrate.engine import file_session
from python.substrate.fs import godot_io
from python.kernel.errors import AppError
from tests.path_links import create_directory_link, remove_directory_link
from tests.py.live.test_mcp_feedback import mcp, ok
from tests.py.live.test_scene_plan_plugins import physical

pytestmark = pytest.mark.needs_live


def test_reader_loss_is_reported_once_and_next_request_reopens(tmp_path):
    root = tmp_path / 'game'
    root.mkdir()
    (root / 'main.gd').write_bytes(b'extends Node\n')
    before = physical(root)
    files = godot_io.GodotFiles(root)
    key = godot_io.engine(), files.project_root
    try:
        assert files.read_raw('main.gd') == before['main.gd']
        session = godot_io._sessions[key]
        session.proc.kill()
        session.proc.wait(timeout=10)
        with pytest.raises(AppError) as error:
            files.list_entries()
        assert error.value.kind == 'unavailable'
        assert error.value.details == {'stage': 'godot_io', 'reason': 'disconnected'}
        assert key not in godot_io._sessions and not session.temp.exists()
        assert physical(root) == before
        assert files.read_raw('main.gd') == before['main.gd']
        assert godot_io._sessions[key] is not session and physical(root) == before
    finally:
        if key in godot_io._sessions:
            godot_io._sessions.pop(key).close()


def test_directory_opens_do_not_scale_with_depth(tmp_path, monkeypatch):
    # Count actual calls in an instrumented copy of the shipped primitive. No wall-clock gate.
    source = file_session.SCRIPT.read_text('utf-8')
    entry = 'func _perform(root: String, r: Dictionary) -> Dictionary:\n'
    assert source.count(entry) == 1 and 'DirAccess.open(' in source
    counted = source.replace('DirAccess.open(', '_counted_open(').replace(
        entry, entry + '\tif r.op == "count_opens": return {"value": _opens}\n')
    script = tmp_path / 'count.gd'
    script.write_text(counted + '''
var _opens := 0
func _counted_open(path: String) -> DirAccess:
    _opens += 1
    return DirAccess.open(path)
'''.replace('    ', '\t'), encoding='utf-8')
    monkeypatch.setattr(file_session, 'SCRIPT', script)
    root = tmp_path / 'game'
    folder = 'levels/level1/комната 1/player/parts'
    (root / folder).mkdir(parents=True)
    target = folder + '/main.gd'
    with closing(file_session.Session(godot_io.engine(), str(root))) as session:
        for version in [b'first', b'other', b'again']:
            (root / target).write_bytes(version)
            entries = session.request(dict(op='list', rel=folder, limit=5))['value']
            assert entries == [[['main.gd', False]], 1, False]
            assert b64decode(session.request(dict(op='read', rel=target, limit=5))['value']) == version
        # One probe per process plus at most one actual listing per operation.
        assert 1 <= session.request(dict(op='count_opens', rel=''))['value'] <= 4


def test_warm_python_and_godot_checks_reject_replaced_ancestor(tmp_path, monkeypatch):
    root = tmp_path / 'game'
    parent = root / 'a' / 'b'
    (parent / 'c').mkdir(parents=True)
    (parent / 'c/main.gd').write_bytes(b'original')
    outside = tmp_path / 'outside'
    (outside / 'c').mkdir(parents=True)
    (outside / 'c/main.gd').write_bytes(b'private')
    fs = godot_io.GodotFiles(root)
    path = 'a/b/c/main.gd'
    packet = dict(op='read', rel=path, limit=16)
    with closing(file_session.Session(godot_io.engine(), str(root))) as session:
        assert b64decode(session.request(packet)['value']) == b'original'
        assert fs.read_raw(path) == b'original'
        parent.rename(root / 'saved')
        create_directory_link(outside, parent)
        try:
            # Both checks must independently reject the replacement, including its children.
            with monkeypatch.context() as patch:
                patch.setattr(godot_io, 'request', lambda *a, **k: pytest.fail('link reached Godot'))
                with pytest.raises(PermissionError):
                    fs.read_text(path)
                with pytest.raises(PermissionError):
                    fs.list_entries('a/b/c')
            assert session.request(packet) == {'errno': errno.EACCES}
            assert session.request(dict(op='list', rel='a/b/c', limit=16)) == {'errno': errno.EACCES}
        finally:
            remove_directory_link(parent)
        (root / 'saved').rename(parent)
        assert fs.read_text(path) == 'original'
        assert b64decode(session.request(packet)['value']) == b'original'


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_deep_search_order_context_and_same_timestamp_change(mcp):
    client, project = mcp
    files = [f'levels/{i:02}/map/objects/игрок/part.gd' for i in range(34)]
    data = 'func move():\r\n\tvar x = 1\r\n\tstep(x)\r\n\tpass\r\n# next'.encode('utf-8-sig')
    for rel in reversed(files + ['.godot/no.gd', 'addons/other/no.gd', '.agent_history/no.gd']):
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_bytes(data)
    client.rpc('initialize', protocolVersion='2025-11-25', capabilities={}, clientInfo={'name':'test','version':'1'})
    args = dict(query='step(x)', format='full', include_function=True, metrics=True)
    before = physical(project)
    first = ok(client, 'search', offset=0, **args)
    assert first['next_offset'] == 30 and first['truncated']
    second = ok(client, 'search', offset=30, **args)
    assert second['next_offset'] is None and not second['truncated']
    rows = first['matches'] + second['matches']
    assert [row['path'] for row in rows] == ['res://' + name for name in files]
    for row in rows:
        assert row['line'] == 3 and row['function'] == 'move'
        assert row['snippet'] == '1: func move():\n2: \tvar x = 1\n3: \tstep(x)\n4: \tpass\n5: # next'
    assert physical(project) == before
    target = project / files[0]
    stamp = target.stat().st_mtime_ns
    target.write_bytes(data.replace(b'step(x)', b'stop(x)'))
    os.utime(target, ns=(stamp, stamp))
    changed = physical(project)
    current = ok(client, 'search', offset=0, max_results=200, **args)
    assert current['matches'] == rows[1:] and current['metrics']['matches'] == 33
    assert current['metrics']['files_scanned'] == first['metrics']['files_scanned'] == 35
    assert physical(project) == changed
