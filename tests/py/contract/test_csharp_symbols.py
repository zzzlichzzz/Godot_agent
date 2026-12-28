"""A read-only, mixed C#/GDScript project; declarations are checked against source coordinates."""
import os
import sys

import pytest

from python.runtime.bootstrap import build_agent


GRID = '''using Godot;
namespace Game;
public partial class Grid : Node {
    public Grid Unsupported(Grid blocks, Vector3[] cut, Vector3[] faces)
    { return blocks; }
    public int Combine(int x, int y) => x + y;
    public int Combine(int x) => x;
    [Signal] public delegate void BrokenEventHandler(int index);
    [Export] public int Size { get; set; }
    public const int Max = 9;
    public enum Mode { Empty, Full }
    public void Rebuild() { Size = Max; }
}
'''
MORE = '''namespace Game {
partial class Grid {
    void Run(Grid grid, dynamic other) {
        this.Unsupported(grid, null, null);
        grid.Unsupported(grid, null, null);
        other.Unsupported(grid, null, null);
        // grid.Unsupported(grid, null, null);
        GD.Print("Unsupported");
        Call("Unsupported", grid, null, null);
        grid.Size = Combine(42);
        EmitSignal(SignalName.Broken, Max);
        var status = Mode.Full;
        grid.Call("gd_jump");
    }
}}
'''
SCENE = '''[gd_scene load_steps=3 format=3]
[ext_resource type="Script" path="res://Grid.cs" id="1"]
[ext_resource type="Script" path="res://Other.cs" id="2"]
[node name="Grid" type="Node"]
script = ExtResource("1")
[node name="Other" type="Node" parent="."]
script = ExtResource("2")
[connection signal="Broken" from="." to="." method="Rebuild"]
[connection signal="Broken" from="Other" to="Other" method="Rebuild"]
'''


def snapshot(game):
    return {f.relative_to(game): f.read_bytes() for f in game.rglob('*') if f.is_file()}


@pytest.fixture
def game(tmp_path):
    for path, text in [('project.godot','config_version=5\n'), ('Grid.cs', GRID), ('More.cs', MORE),
                       ('level.tscn', SCENE), ('break.gd', 'extends Node\nfunc run(grid,blocks,cut,faces):\n'
                        '    grid.Unsupported(blocks,cut,faces)\nfunc gd_jump(): pass\n')]:
        (tmp_path / path).write_bytes(text.replace('\n', '\r\n').encode('utf-8-sig'))
    return build_agent(project_root=str(tmp_path), profile='test')


def lookup(game, name, kind='function', **args):
    response = game.call('usages', dict(kind=kind, old_name=name, **args))
    assert response['ok'], response
    data = response['result']
    rows = data['usages']
    assert rows == sorted(rows, key=lambda r: (r['path'], r['line'], r['column']))
    if 'function_context' not in data:
        assert sum(data['by_link'].values()) == len(rows)
        for level in ('proven','probable','dynamic'):
            assert data[level+'_count'] == sum(r['confidence']==level for r in rows)
    assert all(bool(r['note']) == (r['confidence']!='proven') for r in rows)
    return data


def places(data):
    return {(r['path'][6:], r['line']): r['confidence'] for r in data['usages']}


def test_target_and_callers(game, tmp_path):
    before = snapshot(tmp_path)
    data = lookup(game, 'Unsupported')
    assert data['declaration']=='res://Grid.cs:4:17'
    assert places(data) == {('Grid.cs',4):'proven', ('More.cs',4):'proven', ('More.cs',5):'probable',
                            ('More.cs',6):'probable', ('More.cs',9):'dynamic', ('break.gd',3):'probable'}
    assert len(data['usages']) == 6
    for row in data['usages']:
        line = (tmp_path/row['path'][6:]).read_text('utf-8-sig').splitlines()[row['line']-1]
        assert line[row['column']-1:].startswith('Unsupported')
    assert places(lookup(game, 'gd_jump')) == {('break.gd',4):'proven', ('More.cs',13):'dynamic'}
    assert snapshot(tmp_path) == before


def test_same_spelling_needs_a_locator_and_argument_count_filters_overloads(game, tmp_path):
    for extra in ({}, dict(declaration_path='res://Grid.cs')):
        r = game.call('usages', dict(kind='function', old_name='Combine', **extra))
        assert r['kind']=='invalid_input' and 'Grid.cs:6:' in r['message'] and 'Grid.cs:7:' in r['message']
    assert places(lookup(game, 'Combine', declaration='res://Grid.cs:6')) == {('Grid.cs',6):'proven'}
    assert places(lookup(game, 'Combine', declaration='res://Grid.cs:7')) == {
        ('Grid.cs',7):'proven', ('More.cs',10):'probable'}
    (tmp_path/'Same.cs').write_text('class A { int Do(int a)=>a; int Do(string s)=>0; int F()=>Do(3); }')
    r = game.call('usages', dict(kind='function', old_name='Do', declaration='res://Same.cs:1'))
    assert r['kind']=='invalid_input' and 'Same.cs:1:15' in r['message']
    data = lookup(game, 'Do', declaration='res://Same.cs:1:15')
    assert [(r['link'],r['confidence']) for r in data['usages']] == [('declaration','proven'),('call','probable')]
    assert game.call('usages', dict(kind='function', old_name='Do', declaration='res://Same.cs:1:16'))['kind']=='not_found'


def test_distinct_type_and_namespace_are_not_the_target(game, tmp_path):
    (tmp_path/'Other.cs').write_text('''namespace Other;
class Grid { void Unsupported() {} void F(){ this.Unsupported(); Unsupported(); } }
class Caller { void Run(Grid grid){ grid.Unsupported(); } }
''')
    assert game.call('usages', dict(kind='function',old_name='Unsupported'))['kind']=='invalid_input'
    result = lookup(game, 'Unsupported', declaration_path='res://Grid.cs')
    assert not any(r['path'].endswith('/Other.cs') for r in result['usages'])
    assert {p for p in places(lookup(game,'Grid','class_name',declaration_path='res://Grid.cs')) if p[0]=='Other.cs'}==set()


def test_types_members_signals_enums_and_scene_endpoints(game):
    types = places(lookup(game,'Grid','class_name',declaration_path='res://Grid.cs'))
    assert types[('Grid.cs',3)]==types[('More.cs',2)]=='proven' and ('More.cs',3) in types
    assert ('More.cs',10) in places(lookup(game,'Size','variable'))
    assert ('More.cs',11) in places(lookup(game,'Max','const'))
    assert ('More.cs',12) in places(lookup(game,'Full','enum_member'))
    assert ('More.cs',12) in places(lookup(game,'Mode','enum'))
    for name,kind in [('Broken','signal'), ('Rebuild','function')]:
        where = places(lookup(game,name,kind))
        assert where[('level.tscn',8)]=='proven' and ('level.tscn',9) not in where
        if name=='Broken': assert ('More.cs',11) in where


def test_context_isolated_to_member_and_same_owner(game, tmp_path):
    data = lookup(game,'Rebuild',function_context=True)
    card = data['function_context']
    assert (card['start_line'],card['end_line'],card['body'])==(12,12,GRID.splitlines()[11])
    assert {m['name'] for m in card['members']}=={'Size','Max'}
    (tmp_path/'Tiny.CS').write_text('class Tiny { int x; int Go(int x) => x; int Foo() => this.x; }')
    assert lookup(game,'Go',function_context=True)['function_context']['members']==[]
    assert len(lookup(game,'Foo',function_context=True)['function_context']['members'])==1
    xs = lookup(game,'x','variable')['usages']
    assert len(xs)==2 and xs[0]['link']=='declaration'


def test_partial_and_ambiguous_calls_never_authorize_a_plan(game, tmp_path):
    before=snapshot(tmp_path)
    args=dict(kind='function', old_name='Unsupported', new_name='Changed', declaration='res://Grid.cs:4')
    assert not game.call('write_preview',dict(**args,allow_unverified=True,mode='probable'))['ok']
    assert snapshot(tmp_path)==before


def test_missing_dependencies_unreadable_source_and_access_policy(game,tmp_path,monkeypatch):
    for path in ['res://addons/foreign/Grid.cs','res://.agent_history/Grid.cs','res://../Grid.cs']:
        for scope in [dict(declaration_path=path),dict(declaration=path+':3')]:
            assert game.call('usages',dict(kind='function',old_name='Unsupported',**scope))['kind']=='denied'
    (tmp_path/'Bad.cs').write_text('class Broken { void Unsupported( {')
    assert lookup(game, 'Unsupported', declaration_path='res://Grid.cs')['incomplete']
    assert game.call('usages', dict(kind='function',old_name='Unsupported',declaration_path='res://Bad.cs'))['kind']=='invalid_input'
    monkeypatch.setitem(sys.modules, 'tree_sitter_c_sharp', None)
    assert game.call('usages',dict(kind='function',old_name='Unsupported',declaration_path='res://Grid.cs'))['kind']=='unavailable'
    assert lookup(game,'gd_jump',declaration_path='res://break.gd')['incomplete']


def test_gd_cs_name_collision_unknown_receiver_strings_and_freshness(game,tmp_path):
    p=tmp_path/'Extra.gd'
    p.write_text('func Rebuild(): pass\nfunc run(other):\n    other.call("Rebuild")\n    print("Rebuild")\n')
    assert game.call('usages',dict(kind='function',old_name='Rebuild'))['kind']=='invalid_input'
    query=dict(declaration_path='res://Grid.cs')
    data=lookup(game,'Rebuild',**query)
    assert [(line,c) for (path,line),c in places(data).items() if path=='Extra.gd']==[(3,'dynamic')]
    stat=p.stat(); p.write_bytes(p.read_bytes().replace(b'.call("Rebuild")', b'.call("Refresh")'))
    os.utime(p,ns=(stat.st_atime_ns,stat.st_mtime_ns))
    assert ('Extra.gd',3) not in places(lookup(game,'Rebuild',**query))


def test_partial_class_inference_and_unrelated_typed_receiver(game, tmp_path):
    other = tmp_path/'Foreign.cs'
    previous = lookup(game,'Grid','class_name')
    assert previous['declaration'] == 'res://Grid.cs:3:22'
    assert [r['path'] for r in previous['usages'] if r['link']=='declaration']==['res://Grid.cs','res://More.cs']
    other.write_text('''namespace Foreign;
class Grid {
    public void Rebuild() {}
    void Test() { this.Rebuild(); Rebuild(); }
}
class C {
    void Run(Grid grid, Game.Grid main){
        grid?.Rebuild();
        main?.Rebuild();
        new Grid().Rebuild();
    }
}
''')
    assert game.call('usages',dict(kind='class_name',old_name='Grid'))['kind']=='invalid_input'
    refs = places(lookup(game,'Rebuild',declaration_path='res://Grid.cs'))
    assert {n for (p,n) in refs if p=='Foreign.cs'}=={9}
    other_types = places(lookup(game,'Grid','class_name',declaration_path='res://Grid.cs'))
    assert {n for (p,n) in other_types if p=='Foreign.cs'} == {7}


def test_partial_type_and_static_calls_with_a_namesake_in_another_namespace(game, tmp_path):
    (tmp_path/'Hero.cs').write_bytes(b'using Godot;\npublic partial class Hero : Node {}\n')
    (tmp_path/'Extra.cs').write_bytes(b'public partial class Hero { public static string PartMarker() => "EXTRA_READY"; }\n')
    (tmp_path/'Caller.cs').write_bytes(
        b'using Godot;\nclass Caller { void Run() {\n'
        b'    GD.Print(typeof(Hero).Name, typeof(Node).IsAssignableFrom(typeof(Hero)), Hero.PartMarker());\n} }\n')
    (tmp_path/'Foreign.cs').write_bytes(
        b'namespace Other {\n    public class Hero { public static string PartMarker() => "OTHER"; }\n'
        b'    public static class Test { public static string Call() => Hero.PartMarker(); }\n}\n')
    before = snapshot(tmp_path)
    ambiguous = game.call('usages', dict(kind='class_name', old_name='Hero'))
    assert ambiguous['kind'] == 'invalid_input' and 'declaration' in ambiguous['hint']

    def sites(path, name='Hero', kind='class_name'):
        result = lookup(game, name, kind, declaration_path='res://'+path)
        return [(r['path'][6:], r['line'], r['column'], r['link'], r['confidence']) for r in result['usages']]

    assert sites('Hero.cs') == sites('Extra.cs') == [
        ('Caller.cs', 3, 21, 'type', 'probable'), ('Caller.cs', 3, 70, 'type', 'probable'),
        ('Caller.cs', 3, 78, 'identifier', 'probable'), ('Extra.cs', 1, 22, 'declaration', 'proven'),
        ('Hero.cs', 2, 22, 'declaration', 'proven')]
    assert sites('Foreign.cs') == [
        ('Foreign.cs', 2, 18, 'declaration', 'proven'), ('Foreign.cs', 3, 63, 'identifier', 'probable')]
    assert sites('Extra.cs', 'PartMarker', 'function') == [
        ('Caller.cs', 3, 83, 'call', 'probable'), ('Extra.cs', 1, 50, 'declaration', 'proven')]
    assert sites('Foreign.cs', 'PartMarker', 'function') == [
        ('Foreign.cs', 2, 46, 'declaration', 'proven'), ('Foreign.cs', 3, 68, 'call', 'probable')]
    assert snapshot(tmp_path) == before


def test_scopes_local_functions_and_keywords(game,tmp_path):
    text = '''class Local {
    int score;
    void func() {}
    void @class() {}
    void Go(int[] values) {
        foreach (int score in values) { Print(score); }
        var x = values.Select(score => score + 1);
        { int score = 42; Print(score); }
        Print(score);
        void Inner(){ func(); }
        Inner(); @class();
    }
    void Another() { new Other().Inner(); }
}'''
    (tmp_path/'Local.cs').write_text(text,encoding='utf-8')
    assert places(lookup(game,'score','variable'))=={('Local.cs',2):'proven',('Local.cs',9):'proven'}
    assert places(lookup(game,'Inner'))=={('Local.cs',10):'proven',('Local.cs',11):'proven'}
    assert places(lookup(game,'func'))[('Local.cs',10)]=='proven'
    assert places(lookup(game,'@class'))=={('Local.cs',4):'proven',('Local.cs',11):'proven'}


def test_mixed_reference_roles_and_arity(game,tmp_path):
    (tmp_path/'Extra.gd').write_text('''func test(grid):
    grid.Combine(3, [foo(1, 2)])
    grid.Combine(1)
    grid.call("Size")
    grid.get("Size")
    grid.emit_signal("Rebuild")
    var c = Callable(grid, &"Rebuild")
''')
    (tmp_path/'Call.cs').write_text('''class Host {
    public void Go(dynamic other) {
        other.Call("Size");
        other.Get("Size");
        other.EmitSignal("Rebuild");
        var c = new Callable(other, "Rebuild");
    }
}''')
    for line,expected in [(6,2),(7,3)]:
        data = lookup(game,'Combine',declaration=f'res://Grid.cs:{line}')
        assert [n for path,n in places(data) if path=='Extra.gd']==[expected]
    for name,kind,expected in [('Size','variable',{('Extra.gd',5),('Call.cs',4)}),
                               ('Rebuild','function',{('Extra.gd',7),('Call.cs',6)})]:
        data = lookup(game,name,kind)
        assert {p for p,c in places(data).items() if c=='dynamic'}==expected


def test_unicode_generic_calls_and_ambiguity(game,tmp_path):
    source = '''class Имя {
    /*яя*/ public void Открыть<T>(T x, int n = 1) {}
    void Test(){ Открыть<int>(1); this.Открыть("да", 2); }
}'''
    (tmp_path/'Я.cs').write_bytes(source.replace('\n','\r\n').encode('utf-8-sig'))
    data = lookup(game,'Открыть')
    assert len(data['usages']) == 3
    for row in data['usages']:
        assert source.splitlines()[row['line']-1][row['column']-1:].startswith('Открыть')
    assert data['proven_count']==3


def test_conditional_symbols_are_not_proof_and_missing_sources_remain_visible(game, tmp_path):
    (tmp_path/'Condition.cs').write_text('''class DebugOnly {
#if TOOLS
    void ShowTool() {}
#endif
    void Try() { ShowTool(); }
}''')
    assert places(lookup(game,'ShowTool'))=={('Condition.cs',3):'proven',('Condition.cs',5):'probable'}
    (tmp_path/'Condition.cs').write_text('class DebugOnly { void ShowTool( ')
    assert lookup(game,'gd_jump')['incomplete']
    assert lookup(game,'Unsupported')['incomplete']
    assert game.call('usages',dict(kind='function',old_name='ShowTool'))['kind']=='invalid_input'


def test_card_budget_constructor_and_godot_member_names(game,tmp_path):
    text = '''using Godot;
class Foo : Node {
    public Foo(int value) {}
    public int Count { get; set; }
    public void Refresh() {
        GD.Print(PropertyName.Count);
        var obj = new Foo(4);
''' + ('        Count++;\n' * 700) + '''    }
    public void Batch(){
''' + ('        Refresh();\n' * 80) + '''    }
}'''
    (tmp_path/'Foo.cs').write_text(text)
    assert places(lookup(game,'Foo'))=={('Foo.cs',3):'proven',('Foo.cs',7):'probable'}
    assert places(lookup(game,'Count','variable'))[('Foo.cs',6)]=='probable'
    card = lookup(game,'Refresh',function_context=True)
    assert card['proven_count']==81 and card['function_context']['body_truncated']
    assert card['function_context']['omitted_usages']==81-len(card['usages'])>0


def test_identical_name_on_csharp_and_gdscript_receiver(game, tmp_path):
    (tmp_path/'Other.gd').write_text('''class_name Other
func Rebuild(): pass
func _ready():
    self.Rebuild()
    var target: Other
    target.Rebuild()
    var world: Grid
    world.Rebuild()
''')
    on_cs = places(lookup(game, 'Rebuild', declaration_path='res://Grid.cs'))
    assert {n for file,n in on_cs if file=='Other.gd'}=={8}
    (tmp_path/'Spawn.cs').write_text('''class Spawn {
    void Make(Grid grid, dynamic other) {
        grid.Rebuild();
        other.Rebuild();
    }
}''')
    on_gd = places(lookup(game,'Rebuild',declaration_path='res://Other.gd'))
    assert {n for file,n in on_gd if file=='Spawn.cs'}=={4}


def test_inherited_member_and_receiver_shadowing(game, tmp_path):
    (tmp_path/'Child.gd').write_text('''extends Grid
func go():
    Rebuild()
    Size = 2
func show(Size):
    print(Size)
''')
    (tmp_path/'Alien.gd').write_text('extends "res://Unrelated.cs"\nfunc check():\n    Rebuild()\n')
    (tmp_path/'Foreign.cs').write_text('''namespace Elsewhere;
class Foreign { public void Rebuild(){} }
class Runner {
    Foreign local;
    Game.Grid main;
    void Run() {
        local.Rebuild();
        main.Rebuild();
    }
}''')
    called = places(lookup(game,'Rebuild',declaration_path='res://Grid.cs'))
    assert {(p,n) for p,n in called if p in ('Foreign.cs','Child.gd','Alien.gd')} == {('Foreign.cs',8),('Child.gd',3)}
    assert {n for p,n in places(lookup(game,'Size','variable')) if p=='Child.gd'} == {4}


def test_named_arguments_are_not_proven_field_uses(game,tmp_path):
    (tmp_path/'Named.cs').write_text('''class Named {
    int value;
    void Show(int value) { Print(value); }
    void Call() { Show(value: 4); }
    void ShowThis() { Show(value: value); }
}''')
    rows = lookup(game,'value','variable')['usages']
    assert [(x['line'],x['column']) for x in rows] == [(2,9),(5,35)]


def test_local_gd_variables_do_not_gain_unrelated_csharp_callers(game,tmp_path):
    (tmp_path/'Local.gd').write_text('func go():\n    var hp = 1\n    return hp\n')
    (tmp_path/'Stats.cs').write_text('class Stats { void Run(dynamic hero) { hero.hp++; hero.Get("hp"); }}')
    refs = places(lookup(game, 'hp', 'variable', declaration_path='res://Local.gd'))
    assert all(path == 'Local.gd' for path, line in refs)
