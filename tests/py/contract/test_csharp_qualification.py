"""Qualified C# references, against the calls checked in Godot .NET."""
import pytest

from python.runtime.bootstrap import build_agent
from tests.py.contract.test_csharp_gameplay import project
from tests.py.contract.test_csharp_symbols import lookup, snapshot


CALLER = '''using Godot;
using MyHero = global::Hero;
using ForeignHero = Other.Hero;
using Zone = global::Other;
public partial class Caller : Node {
    public override void _Ready() {
        GD.Print("CALLER_READY"); GD.Print("FOREIGN=", Other.Test.Call());
GD.Print("GLOBAL=", global::Hero.PartMarker());
GD.Print("QUAL=", Other.Hero.PartMarker());
GD.Print("ALIAS=", MyHero.PartMarker());
GD.Print("FOREIGN_ALIAS=", ForeignHero.PartMarker());
GD.Print("NS_ALIAS=", Zone.Hero.PartMarker());
GD.Print("NS_COLON=", Zone::Hero.PartMarker());
GD.Print("NESTED=", Other.Test.Global());
GD.Print("TYPE=" + typeof(Hero).Name + " NODE=" + typeof(Godot.Node).IsAssignableFrom(typeof(Hero)) + " PART=" + Hero.PartMarker());
    }
}
'''
FOREIGN = '''namespace Other {
    public class Hero { public static string PartMarker() => "OTHER"; }
    public static class Test { public static string Global() => global::Hero.PartMarker(); public static string Call() => Hero.PartMarker(); }
}
'''


def sources(root):
    for path, text in [('Hero.cs', 'using Godot; public partial class Hero : Node {}'),
                       ('Extra.cs', 'public partial class Hero { public static string PartMarker() => "EXTRA_READY"; }'),
                       ('Caller.cs', CALLER), ('Foreign.cs', FOREIGN)]:
        (root / path).write_bytes(text.replace('\n', '\r\n').encode('utf-8-sig'))


@pytest.fixture
def game(tmp_path):
    (tmp_path / 'project.godot').write_bytes(b'config_version=5\n')
    sources(tmp_path)
    return build_agent(project_root=str(tmp_path), profile='test')


def sites(game, path, name, only=None):
    kind = 'class_name' if name == 'Hero' else 'function'
    rows = lookup(game, name, kind, declaration_path='res://' + path + '.cs')['usages']
    uses = [r for r in rows if r['link'] != 'declaration']
    assert all(r['confidence'] == 'probable' for r in uses)
    return [(r['path'][6:-3], r['line'], r['column']) for r in uses if not only or r['path'] == 'res://'+only+'.cs']


def test_global_and_other_method_calls_have_disjoint_locations(game, tmp_path):
    before = snapshot(tmp_path)
    assert sites(game, 'Extra', 'PartMarker') == [
        ('Caller', 8, 34), ('Caller', 10, 27), ('Caller', 15, 119), ('Foreign', 3, 78)]
    assert sites(game, 'Foreign', 'PartMarker') == [
        ('Caller', 9, 30), ('Caller', 11, 40), ('Caller', 12, 33), ('Caller', 13, 34), ('Foreign', 3, 128)]
    assert snapshot(tmp_path) == before


def test_qualified_type_references_keep_original_identifier_coordinates(game, tmp_path):
    before = snapshot(tmp_path)
    assert sites(game, 'Hero', 'Hero') == sites(game, 'Extra', 'Hero') == [
        ('Caller', 2, 24), ('Caller', 8, 29), ('Caller', 15, 27), ('Caller', 15, 94),
        ('Caller', 15, 114), ('Foreign', 3, 73)]
    assert sites(game, 'Foreign', 'Hero') == [
        ('Caller', 3, 27), ('Caller', 9, 25), ('Caller', 12, 28), ('Caller', 13, 29), ('Foreign', 3, 123)]
    assert snapshot(tmp_path) == before


def test_namespace_blocks_and_parameter_shadowing_do_not_leak_aliases(game, tmp_path):
    (tmp_path / 'Scoped.cs').write_bytes(b'''using H = Other.Hero;
namespace A { using H = global::Hero;
class X {
void F(Other.Hero H){ H.PartMarker(); }
string G() => H.PartMarker();
} }
namespace A { class Y { string G() => H.PartMarker(); } }
namespace Other { class Z { string G() => global::Hero.PartMarker(); } }
''')
    assert [n for _, n, _ in sites(game, 'Extra', 'PartMarker', 'Scoped')] == [5, 8]
    assert [n for _, n, _ in sites(game, 'Foreign', 'PartMarker', 'Scoped')] == [4, 7]


def test_conditional_alias_does_not_choose_a_branch(game, tmp_path):
    (tmp_path / 'Open.cs').write_bytes(b'''#if TOOLS
using H = Other.Hero;
#else
using H = global::Hero;
#endif
class X { string Run() => H.PartMarker(); }
''')
    for owner in ('Extra', 'Foreign'):
        assert sites(game, owner, 'PartMarker', 'Open') == [('Open', 6, 29)]


def test_ask_filters_qualified_callers_using_the_same_owners(project):
    root, ask = project
    sources(root)
    text = ask('Other.Hero.PartMarker')
    for line in (9, 11, 12, 13):
        assert f'Caller.cs:{line}:' in text, text
    for line in (8, 10, 15):
        assert f'Caller.cs:{line}:' not in text, text
    assert 'Foreign.cs:3:128' in text and 'Foreign.cs:3:78' not in text
