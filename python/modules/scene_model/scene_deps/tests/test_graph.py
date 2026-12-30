"""Trace only direct, permitted, bounded links; incomplete evidence stays visible."""
import errno
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.kernel.schema import validate
from .. import app, settings, tools


def trace(files, seen, root='src/main.gd'):
    class Files:
        def read_raw(self, path):
            seen.append(path)
            content = files[path]
            if isinstance(content, Exception):
                raise content
            return content if isinstance(content, bytes) else content.encode()

    ctx = SimpleNamespace(path_policy=PathPolicy(), port=lambda name: Files())
    result = app.call('scene_deps', {'path': root, 'graph': True}, ctx)
    assert not validate(result, tools.SCENE_DEPS.result)
    return result['graph']


def test_exact_direct_loads_multiline_literals_and_partial_inputs():
    files = {'src/main.gd': '''extends "base.gd"
func f(file):
    var msg = """don't load("res://ignore.gd")
    preload('res://ignore.gd')"""
    # load('never.gd')
    obj.load('skip.gd')
    obj.ResourceLoader.load('other.gd')
    var a = preload(
        'data.tres')
    var b = ResourceLoader.load("res://src/data.tres", "Resource")
    var c = load("res://src/data.tres" + file)
    var d = load("uid://abc")
    var e = load("res://icon.png")
'''.replace('\n', '\r\n').encode('utf-8-sig'),
             'src/base.gd': 'extends Node\n', 'src/data.tres': '[gd_resource type="Resource" format=3]\n[resource]\n'}
    seen = []
    graph = trace(files, seen)
    assert not graph['complete'] and not graph['stops']
    assert [(e['line'], e['kind'], e['target'], e['status']) for e in graph['edges']] == [
        (1, 'extends', 'res://src/base.gd', 'followed'), (8, 'preload', 'res://src/data.tres', 'followed'),
        (10, 'ResourceLoader.load', 'res://src/data.tres', 'shared'), (11, 'load', None, 'dynamic'),
        (12, 'load', None, 'uid'), (13, 'load', 'res://icon.png', 'unsupported')]
    assert seen == list(files)


def test_bad_paths_never_access_fs_or_leak_errors():
    blocked = ['res://addons/hidden.gd', 'res://.agent_history/file.cs', 'res://.godot/x.gd',
               'res://../other.gd', '/other.gd', 'C:/private.gd', 'user://private.gd', 'https://host/x.gd',
               'res://.git/private.gd', 'res://foo:bar.gd', 'res:///absolute.gd']
    data = {'link.gd': PermissionError('HOST-SECRET'), 'missing.gd': FileNotFoundError('HOST-SECRET'),
            'error.gd': OSError(errno.EIO, 'HOST-SECRET'), 'big.gd': OSError(errno.EFBIG, 'HOST-SECRET'),
            'broken.gd': b'\xff', 'bad.gd': 'var a = load("broken)\n', 'binary.gd': b'x\0'}
    main = ''.join(f'load("{path}")\n' for path in blocked + list(data))
    seen = []
    graph = trace({'src/main.gd': main, **data}, seen)
    assert not graph['complete'] and seen == ['src/main.gd', *data]
    assert 'HOST-SECRET' not in str(graph)
    assert [e['status'] for e in graph['edges']] == ['denied'] * (len(blocked) + 1) + [
        'not_found', 'unavailable', 'file_too_large', 'invalid', 'invalid', 'invalid']
    assert all(e['target'] is None for e in graph['edges'] if e['status'] == 'denied')


def test_cycle_and_reused_targets_are_complete_and_do_not_reopen_sources():
    files = {'src/main.gd': 'load("a.gd")\nload("b.gd")', 'a.gd': 'load("b.gd")',
             'b.gd': 'load("a.gd")\nload("src/main.gd")'}
    seen = []
    graph = trace(files, seen)
    assert graph['complete'] and seen == list(files)
    assert [e['status'] for e in graph['edges']] == ['followed', 'followed', 'cycle', 'cycle', 'shared']


def test_distinguish_packed_scene_from_instance_and_ignore_fake_headers():
    files = {'level/main.tscn': '''[gd_scene format=3]
; [ext_resource type="Script" path="res://absent.cs" id="1"]
[ext_resource type="PackedScene" path="prefab.tscn" id="2"]
[node name="Example" type="Node"]
metadata/template = ExtResource("2")
metadata/description = "multi
[ext_resource type=\\"Script\\" path=\\"res://wrong.gd\\" id=\\"x\\"]
line"
''', 'level/prefab.tscn': '[gd_scene format=3]\n[node name="N" type="Node"]\n'}
    seen = []
    graph = trace(files, seen, 'level/main.tscn')
    assert seen == list(files) and graph['complete']
    assert graph['edges'] == [dict(source='res://level/main.tscn', line=3, kind='resource',
                                   target='res://level/prefab.tscn', status='followed')]


def test_csharp_loader_arguments_only_and_no_implied_compiler_checks(monkeypatch):
    from python.formats import csharp
    files = {'src/main.gd': 'load("Hero.cs")', 'Hero.cs': '''using Godot;
class Hero {
    string text = "GD.Load(\\"secret.gd\\")";
    // GD.Load("res://ignored.gd");
    object Get() => global::Godot.GD.Load<Resource>(@"res://data.tres");
    object Root() => ResourceLoader.Load(path: "src/main.gd");
    object More(string p) => GD.Load<Resource>($"res://{p}.tres");
}
''', 'data.tres': '[gd_resource type="Resource" format=3]\n[resource]\n'}
    seen = []
    graph = trace(files, seen)
    assert seen == list(files) and not graph['complete']
    assert [(e['line'], e['kind'], e['status']) for e in graph['edges']] == [
        (1, 'load', 'followed'), (5, 'GD.Load', 'followed'), (6, 'ResourceLoader.Load', 'cycle'),
        (7, 'GD.Load', 'dynamic')]
    files['Hero.cs'] = 'class Hero {'
    assert trace(files, [])['edges'][0]['status'] == 'invalid'
    def fail(_):
        raise csharp.ParserUnavailable
    monkeypatch.setattr(csharp, 'parse_bytes', fail)
    assert trace(files, [])['edges'][0]['status'] == 'parser_unavailable'


def test_caps_on_edges_files_and_graph_bytes(monkeypatch):
    files = {'src/main.gd': 'load("a.gd")\nload("b.gd")\nload("c.gd")',
             'a.gd': 'extends Node', 'b.gd': 'extends Node', 'c.gd': 'extends Node'}
    with monkeypatch.context() as change:
        change.setattr(settings, 'GRAPH_EDGES', 2)
        seen = []
        graph = trace(files, seen)
        assert not graph['complete'] and len(graph['edges']) == 2 and seen == list(files)[:3]
        assert graph['stops'] == [dict(source='res://src/main.gd', line=3, reason='edge_limit')]
    for cap, size, status in [('GRAPH_FILES', 2, 'file_limit'), ('GRAPH_BYTES', len(files['src/main.gd']) + 12, 'byte_limit')]:
        with monkeypatch.context() as change:
            change.setattr(settings, cap, size)
            seen = []
            graph = trace(files, seen)
            assert not graph['complete'] and seen == list(files)[:2]
            assert [e['status'] for e in graph['edges']] == ['followed', status, status]


@pytest.mark.parametrize('path', ['Main.scn', 'Data.tres', 'Player.cs'])
def test_no_graph_from_unsupported_root(path):
    with pytest.raises(AppError) as exc:
        trace({}, [], path)
    assert exc.value.kind == 'invalid_input'
