"""Only direct Godot resource arguments can become C# rename deltas."""
import pytest

from python.formats.csharp import IncompleteSource
from python.formats.csharp.resource_paths import ResourcePathScan, UncertainPath


MOVES = {'res://Scripts/Hero.gd': 'res://Actors/Champion.gd'}


def rewrite_loads(text, moves, *, directory=None):
    return ResourcePathScan(moves, directory=directory).rewrite(text)


def test_qualified_named_and_verbatim_arguments_preserve_offsets_and_trivia():
    text = ('using Godot;\r\n// Автор: 🎮\rGD.Load<Script>("res://Scripts/Hero.gd");\n'
            'global::Godot.GD /*a*/ .Load(path: /*b*/ @"Scripts/Hero.gd");\r\n'
            'Godot.ResourceLoader.Load<Script>(typeHint: "Script", path: "./Scripts/Hero.gd");\n'
            'ResourceLoader.Exists("Scripts/./Hero.gd", "Script");\r\n')
    expected = text.replace('Scripts/Hero.gd', 'Actors/Champion.gd').replace('Scripts/./Hero.gd', 'Actors/Champion.gd')
    assert rewrite_loads(text, MOVES) == (expected, 4)


def test_directory_matches_whole_components_and_multiple_resources_in_one_pass():
    text = ('using Godot;\nResourceLoader.ListDirectory("res://Scripts/");\n'
            'ResourceLoader.LoadThreadedRequest("Scripts/A.tres");\n'
            'ResourceLoader.LoadThreadedGet("Scripts/A.tres");\n'
            'GD.Load("res://Scripts/Б/Hero.gd");\nGD.Load("res://Scripts2/Hero.gd");')
    assert rewrite_loads(text, {}, directory=('res://Scripts', 'res://Game/Actors')) == (
        text.replace('Scripts/', 'Game/Actors/'), 4)


def test_skip_other_apis_arguments_text_and_comments():
    text = '''using Godot;
// GD.Load("res://Scripts/Hero.gd");
/* ResourceLoader.Load(path); */
string data = "res://Scripts/Hero.gd";
var example = """GD.Load("res://Scripts/Hero.gd")""";
GD.Print("res://Scripts/Hero.gd");
Some.GD.Load("res://Scripts/Hero.gd");
Other.Load<Script>("res://Scripts/Hero.gd");
ResourceLoader.Load("res://other.tres", "res://Scripts/Hero.gd");
ResourceLoader.Exists("user://Scripts/Hero.gd");
GD.Load("uid://bc0srd1urk0p7");
GD.Load("res://Scripts/Hero.gd.bak");'''
    assert rewrite_loads(text, MOVES) == (text, 0)


@pytest.mark.parametrize('argument', [
    'path', '$"res://Scripts/{name}.gd"', '"Scripts/" + name', '"""Scripts/Hero.gd"""',
    '"Scripts/\\u0048ero.gd"', '@"Scripts\\Hero.gd"', '"res://scripts/hero.gd"', 'name: "other"',
])
def test_ambiguous_argument_refuses_whole_source_with_line_number(argument):
    text = 'using Godot;\nGD.Load("Scripts/Hero.gd");\nGD.Load<Script>(' + argument + ');'
    with pytest.raises(UncertainPath, match='3:'):
        rewrite_loads(text, MOVES)


@pytest.mark.parametrize('text', [
    'using G = Godot; G.GD.Load("Scripts/Hero.gd");',
    'using G = global::Godot; G::ResourceLoader.Load("Scripts/Hero.gd");',
    'using G = Godot /* type */ .GD; G.Load<Script>("Scripts/Hero.gd");',
    'using G = Godot; namespace A { using H = G.GD; class C { void F() { H.Load("Scripts/Hero.gd"); } } }',
    'using G = Godot; namespace A { using static G.GD; class C { void F() { Load("Scripts/Hero.gd"); } } }',
    'global using G = Godot.GD;',
    'global using static global::Godot.ResourceLoader;',
    'using static Godot.ResourceLoader; Load<Script>("Scripts/Hero.gd");',
    'using static Godot.GD; var f = Load<Script>; f("Scripts/Hero.gd");',
    'using Godot; namespace Game { using G = GD; class A { void F() { G.Load("Scripts/Hero.gd"); } } }',
    'using Godot; namespace Game { using static GD; class A { void F() { Load("Scripts/Hero.gd"); } } }',
    'using Godot; if (obj is { } GD) GD.Load("Scripts/Hero.gd");',
    'using Godot; GD.Load("res://../Scripts/Hero.gd");',
    'using Godot; GD.Load("res://Scripts/Hero.gd::sub");',
    'using Foreign; GD.Load("Scripts/Hero.gd");',
    'namespace A { using Godot; } namespace B { class C { void F() { GD.Load("Scripts/Hero.gd"); } } }',
    'using Godot; using GD = External.Loader; GD.Load("Scripts/Hero.gd");',
    'using Godot; class GD { void Test() { GD.Load("Scripts/Hero.gd"); } }',
    'using Godot; void Test(Loader ResourceLoader) { ResourceLoader.Load("Scripts/Hero.gd"); }',
    'using Godot; foreach (var GD in items) GD.Load("Scripts/Hero.gd");',
    'using Godot; items.ForEach(GD => GD.Load("Scripts/Hero.gd"));',
    'using Godot; var (x, GD) = pair; GD.Load("Scripts/Hero.gd");',
    'using Godot; var q = from GD in items select GD.Load("Scripts/Hero.gd");',
    'using Godot; var q = from x in items let GD = x select GD.Load("Scripts/Hero.gd");',
    r'using Godot; G\u0044.Load("Scripts/Hero.gd");',
    'using Godot; var load = GD.Load<Script>; load("Scripts/Hero.gd");',
    'using Godot; GD.Load("res:///Scripts/Hero.gd");',
])
def test_alias_static_or_shadowed_loader_refuses_an_unproven_binding(text):
    with pytest.raises(UncertainPath):
        rewrite_loads(text, MOVES)


@pytest.mark.parametrize('text', ['class Broken {', 'GD.Load("Scripts/Hero.gd");\x00', '/* comment'])
def test_incomplete_syntax_is_never_a_clean_scan(text):
    with pytest.raises(IncompleteSource):
        rewrite_loads(text, MOVES)


def test_cannot_interpolate_an_unsafe_new_filename_into_csharp():
    with pytest.raises(UncertainPath):
        rewrite_loads('using Godot; GD.Load("Scripts/Hero.gd");', {'res://Scripts/Hero.gd': 'res://bad"name.gd'})


@pytest.mark.parametrize('receiver', ['Godot.GD', 'global::Godot.GD'])
@pytest.mark.parametrize('declared_first', [True, False])
def test_qualified_loader_can_also_be_defined_by_the_project(receiver, declared_first):
    scan = ResourcePathScan(MOVES)
    declaration = 'namespace Godot { public static class GD { public static void Load(string path) {} } }'
    caller = receiver + '.Load("Scripts/Hero.gd");'
    scan.rewrite(declaration if declared_first else caller)
    with pytest.raises(UncertainPath, match='GD'):
        scan.rewrite(caller if declared_first else declaration)


def test_preview_reports_unresolved_calls_between_direct_paths_without_changing_write_refusal():
    source = ('using Godot;\rGD.Load("Scripts/Hero.gd");\rGD.Load(path);\n'
              'ResourceLoader.Exists(@"res://Scripts/Hero.gd");\nGD.Load("uid://bc0srd1urk0p7");')
    assert list(ResourcePathScan(MOVES).preview(source)) == [
        (2, 'Scripts/Hero.gd', True), (3, None, False), (4, 'res://Scripts/Hero.gd', True),
        (5, 'uid://bc0srd1urk0p7', False)]
    with pytest.raises(UncertainPath, match='3:'):
        ResourcePathScan(MOVES).rewrite(source)
