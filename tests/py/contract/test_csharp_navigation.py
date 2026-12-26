"""The same public navigation tools serve .cs and .gd without compiling a game."""
import json
import sys

import pytest

from python.channels.mcp.server import McpServer
from python.kernel.schema import validate
from python.modules.code_intel.functions.tools import FUNCTIONS
from python.modules.project_text.search.tools import SEARCH
from python.runtime.bootstrap import build_agent


MOTOR = '''using Godot;
namespace Demo;
public partial class Motor : CharacterBody3D
{
    // public void Fake() { }
    public string Status => "public void Phantom() {}";

    /// Проверка прыжка
    [Rpc]
    public bool TryGrabLedge(
        bool isJumping, RayCast3D ledge)
    {
        if (!isJumping || !ledge.IsColliding()) return false;
        Velocity = Vector3.Zero;
        return true;
    }

    public int Combine(int x, int y) => x + y;
    public string Combine(
        string x, string y)
    {
        var text = """} public bool Imaginary() {""";
        return x + y;
    }
}
'''
PATH = 'res://code/Motor.CS'


@pytest.fixture
def game(tmp_path):
    root = tmp_path / 'project'
    (root / 'code').mkdir(parents=True)
    (root / 'project.godot').write_bytes(b'config_version=5\n')
    (root / 'code/Motor.CS').write_bytes(MOTOR.replace('\n', '\r\n').encode('utf-8-sig'))
    (root / 'code/motor.gd').write_bytes(b'func combine(x, y): return x + y\n')
    return build_agent(root, 'test', state_dir=tmp_path / 'state')


def result(game, tool='functions', **args):
    reply = game.call(tool, args)
    assert reply['ok'], reply
    data = reply['result']
    assert not validate(data, (FUNCTIONS if tool == 'functions' else SEARCH).result)
    return data


def test_names_all_overloads_and_exact_ranges_in_requested_order(game):
    names = ['TryGrabLedge', 'Combine', 'Combine']
    assert result(game, path=PATH) == result(game, path='code/Motor.CS', names=[]) == dict(path=PATH, names=names)
    found = result(game, path=PATH, names=['Combine', 'Phantom', 'TryGrabLedge', 'combine'])
    assert found['missing'] == ['Phantom', 'combine']
    expected = [('Combine', 18, 18), ('Combine', 19, 24), ('TryGrabLedge', 8, 16)]
    assert found['functions'] == [dict(name=name, start_line=a, end_line=b,
                                       snippet='\n'.join(MOTOR.splitlines()[a-1:b])) for name, a, b in expected]
    assert result(game, path='code/motor.gd')['names'] == ['combine']


def test_hit_labels_do_not_change_order_counts_windows_or_pages(game):
    options = dict(query='public', only_exts=['.cs'], context_lines=2, offset=0)
    plain = result(game, 'search', **options)
    annotated = result(game, 'search', **options, include_function=True, metrics=True)
    assert annotated.pop('metrics')['matches'] == 7
    hits = [(h['line'], h.get('function')) for row in annotated['matches'] for h in [row, *row.get('other_hits', [])]]
    assert hits == [(3, None), (5, None), (6, None), (10, 'TryGrabLedge'), (18, 'Combine'), (19, 'Combine'), (22, 'Combine')]
    for row in annotated['matches']:
        row.pop('function', None)
        row.pop('other_hits', None)
    assert annotated == plain
    page = result(game, 'search', **dict(options, offset=1, max_results=1), include_function=True)
    assert page['next_offset'] == 2 and page['matches'][0]['function'] == 'TryGrabLedge'
    assert result(game, 'search', query='IsColliding', include_function=True)['matches'][0]['function'] == 'TryGrabLedge'


@pytest.mark.parametrize('path,kind', [('../Motor.cs', 'denied'), ('res://addons/other/Motor.cs', 'denied'),
                                       ('res://.agent_history/X.cs', 'denied'), ('res://absent.cs', 'not_found'),
                                       ('res://code/Motor.csproj', 'invalid_input')])
def test_policy_and_missing_files(game, path, kind):
    assert game.call('functions', dict(path=path))['kind'] == kind


def test_partial_source_keeps_literal_results_and_refuses_unreliable_extraction(game, tmp_path):
    (tmp_path / 'project/code/Motor.CS').write_bytes(b'class P { void Bad() { Foo();')
    assert game.call('functions', dict(path=PATH, names=['Bad']))['kind'] == 'invalid_input'
    assert result(game, 'search', query='Foo', include_function=True) == result(game, 'search', query='Foo')


def test_qualified_generic_local_operator_and_same_line_methods(game, tmp_path):
    source = '''namespace Пример {
interface I { void Draw(); }
partial class Мотор : I {
    Мотор() : base() { } ~Мотор() { }
    public static Мотор operator +(Мотор x, Мотор y) => x;
    public static implicit operator int(Мотор x) => 1;
    void I.Draw() { } // not attached
    public T Get<T>(T value) where T : class {
        int Local() => Mark();
        return Call(value, Local());
    }
    string Ноль() => "😀"; int Второй() => Результат();
    int Left() => Sum(1); int Right() => Sum(2);
    class Inner { void @class() { } }
}
}'''
    (tmp_path / 'project/code/Motor.CS').write_bytes(source.encode('utf-8-sig'))
    assert result(game, path=PATH)['names'] == [
        'Draw', 'Мотор', '~Мотор', 'operator +', 'operator int', 'Draw', 'Get', 'Local',
        'Ноль', 'Второй', 'Left', 'Right', '@class']
    snippets = result(game, path=PATH, names=['Второй', 'Draw', 'Get'])['functions']
    assert [r['snippet'] for r in snippets[:3]] == ['int Второй() => Результат();', 'void Draw();', '    void I.Draw() { }']
    assert snippets[3]['start_line'] == 8 and snippets[3]['end_line'] == 11
    for needle, owner in [('результат', 'Второй'), ('Sum', None), ('Mark', 'Local'), ('Call', 'Get'), ('Inner', None)]:
        hit, = result(game, 'search', query=needle, case_insensitive=True, include_function=True)['matches']
        assert hit.get('function') == owner


def test_partial_classes_preprocessor_and_literals(game, tmp_path):
    source = '''partial class A {
    string Text => @"void Ignored(){}";
    delegate void Callback();
    // method docs
    partial void Enter();
#if WINDOWS
    public void Run() { var x = $"{Get()} is not a declaration"; }
#else
    public void Run() => Start();
#endif
}
partial class A { partial void Enter() {} }'''
    (tmp_path / 'project/code/Motor.CS').write_bytes(source.encode('utf8'))
    assert result(game, path=PATH)['names'] == ['Enter', 'Run', 'Run', 'Enter']
    rows = result(game, path=PATH, names=['Enter', 'Run'])['functions']
    assert [(r['start_line'], r['end_line']) for r in rows] == [(4, 5), (12, 12), (7, 7), (9, 9)]


def test_no_parse_for_skipped_pages_or_lookahead(game, tmp_path, monkeypatch):
    from python.formats import csharp
    project = tmp_path / 'project/code'
    for name in ('A', 'B', 'C'):
        (project / (name + '.cs')).write_bytes(('class X { void ' + name + '() { Hit(); } }').encode())
    parse = csharp.methods
    seen = []
    def counted(text):
        seen.append(text)
        return parse(text)
    monkeypatch.setattr(csharp, 'methods', counted)
    data = result(game, 'search', query='Hit()', offset=1, max_results=1, metrics=True, include_function=True)
    assert data['metrics']['matches'] == 3 and data['next_offset'] == 2
    assert data['matches'][0]['function'] == 'B' and seen == ['class X { void B() { Hit(); } }']


def test_optional_hints_do_not_lex_unselected_large_or_unmatched_files(game, tmp_path, monkeypatch):
    from python.formats import csharp
    def forbidden(*args):
        raise AssertionError('unnecessary C# parse')
    monkeypatch.setattr(csharp, 'methods', forbidden)
    assert result(game, 'search', query='Combine')['matches']
    assert not result(game, 'search', query='no such text', include_function=True)['matches']
    (tmp_path / 'project/code/Motor.CS').write_text(MOTOR + ' ' * 262144, encoding='utf8')
    assert 'function' not in result(game, 'search', query='Combine', include_function=True)['matches'][0]


@pytest.mark.parametrize('module', ['tree_sitter_c_sharp', 'tree_sitter'])
def test_missing_source_dependency_does_not_break_reading_gd_or_search(game, monkeypatch, module):
    monkeypatch.setitem(sys.modules, module, None)
    assert game.call('functions', dict(path=PATH))['kind'] == 'unavailable'
    assert result(game, path='code/motor.gd')['names'] == ['combine']
    assert result(game, 'search', query='IsColliding', include_function=True)['matches'][0]['line'] == 13


def test_incompatible_grammar_cannot_give_a_partial_method_list(game, monkeypatch):
    import tree_sitter
    monkeypatch.setattr(tree_sitter, 'Language', lambda _: type('Grammar', (), {'semantic_version': (0, 25, 1)}))
    assert game.call('functions', dict(path=PATH))['kind'] == 'unavailable'
    assert result(game, 'search', query='Combine', include_function=True)['matches'][0]['line'] == 18


@pytest.mark.parametrize('version', ['2025-06-18', '2025-11-25'])
def test_default_mcp_and_json(game, version):
    server = McpServer(game)
    def rpc(method, **params):
        return server.handle(dict(jsonrpc='2.0', id=1, method=method, params=params))['result']
    def view(tool, **kwargs):
        reply = rpc('tools/call', name=tool, arguments=kwargs)
        assert not reply['isError'] and len(reply['content']) == 1
        return reply['content'][0]['text']
    args = dict(path=PATH, names=['Combine'])
    expected = game.call('functions', args)
    assert json.loads(view('functions', **args)) == expected
    guide = rpc('initialize', protocolVersion=version)['instructions']
    assert 'C# methods' in guide and 'overloads' in guide
    assert 'C#' in FUNCTIONS.description and '.cs' in FUNCTIONS.description
    assert json.loads(view('functions', **args, format='full')) == expected
    code = '\n\n'.join(row['snippet'] for row in expected['result']['functions'])
    assert view('functions', **args) == view('functions', **args, format='code') == code
    assert json.loads(view('functions', path=PATH, names=['Combine', 'XYZ']))['result']['missing'] == ['XYZ']
    assert ' [TryGrabLedge]' in view('search', query='IsColliding')
    assert '[TryGrabLedge]' not in view('search', query='IsColliding', include_function=False)
