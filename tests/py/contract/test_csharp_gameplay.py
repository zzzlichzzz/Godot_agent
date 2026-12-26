"""Bilingual gameplay evidence and C# context through the public read-only port."""
import os
import sys

import pytest

from python.modules.context.ask.domain import evidence, terms
from tests.py.context.ask_composition import headless_agent, isolated_activation


def lookup(query, script, *others, budget=8000):
    intent = terms.intent(query)
    assert intent
    return evidence.describe(intent, budget, [('Main.cs', script), *others], False)


@pytest.mark.parametrize('query,code,identifier', [
    ('Захват уступа', 'bool CatchEdge() => ray.IsColliding();', 'CatchEdge'),
    ('Захват уступа', 'void Act() { if (GetNode<RayCast3D>(@"Ledge").IsColliding()) Grab(); }', 'Act'),
    ('Игрок не цепляется за уступ в прыжке', 'bool Tick() => !IsOnFloor() && Edge.IsColliding() && Input.IsActionPressed("grip");', 'Tick'),
    ('Как взобраться по лестнице?', 'void ClimbLadder() { MoveAndSlide(); }', 'ClimbLadder'),
    ('Анимация подъёма по лестнице', 'void Run() => anim.Play("ladder_climb");', 'Run'),
    ('ladder climb animation', 'void Update() { tree.Travel(@"ladder_ascent"); }', 'Update'),
    ('ladder climb animation', 'void Run() => anim.Play(customBlend: 1, name: "ladder_climb");', 'Run'),
    ('Удалить блок', 'void Change() { input.SetBlockSignals(true); blocks.Clear(); }', 'Change'),
    ('remove block', 'void RemoveBlock() => grid.Erase(id);', 'RemoveBlock'),
    ('Сохранение поз', 'void SavePoses() { file.StoreVar(poses); }', 'SavePoses'),
    ('save pose', 'void ЗаписатьПозу() => file.StoreVar(pose);', 'ЗаписатьПозу'),
])
def test_body_evidence_and_pascalcase(query, code, identifier):
    answer = lookup(query, 'class Player {\n    [Rpc]\n    ' + code + '\n}')
    assert f'res://Main.cs:3 {identifier}\n  L3: {code}' in answer and 'C#' in answer, answer


@pytest.mark.parametrize('query,body', [
    ('ledge grab', 'void Update() { input.StripEdges(); input.GrabFocus(); }'),
    ('ledge grab', 'void GrabItem() { GD.Print("ledge"); }'),
    ('ledge grab', 'void GrabLedge() => GD.Print("todo");'),
    ('ledge grab', 'void GrabLedge() { throw new System.NotImplementedException(); }'),
    ('ledge grab', 'void GrabLedge() {}'),
    ('ledge grab', 'void GrabLedge();'),
    ('ledge grab', 'void Grab() { Walk(); } void Edge() { Walk(); }'),
    ('ledge grab', 'void Grab() { void Edge() { Walk(); } Walk(); }'),
    ('ledge grab', 'void Grab() { var f = () => Edge(); Walk(); }'),
    ('ledge grab', 'void Grab() { string s = $"{Edge()}"; }'),
    ('ledge grab', 'void Run() { /* GrabLedge() */ string s = "grab ledge"; }'),
    ('ledge grab', 'void Grab() { if (Input.IsActionPressed(Name("edge"))) Move(); }'),
    ('remove block', 'void Reset() { field.SetBlockSignals(true); field.Clear(); }'),
    ('remove block', 'void Reset() { field.Clear(); field.Text = block; }'),
    ('remove block', 'void RemoveBlock() { shield.Hide(); }'),
    ('save pose', 'void Save() => Log("poses");'),
    ('climb ladder', 'void Run() => anim.Play("ladder_climb");'),
    ('ladder climb animation', 'void ClimbLadder() { MoveAndSlide(); anim.Play("idle"); }'),
    ('ladder climb animation', 'void Run() { anim.Play("climb_from_hang"); anim.Play("ladder_idle"); }'),
    ('ladder climb animation', 'void Run() => audio.Play("ladder_climb");'),
    ('ladder climb animation', 'void Run() => anim.Play("idle", "ladder_climb");'),
    ('ladder climb animation', 'void Run() => GetPlayer("ladder_climb").Play("idle");'),
    ('ladder climb animation', 'void Run() => anim.Play("idle" /* ladder_climb */);'),
    ('ledge grab', 'void Grab() => Input.IsActionPressed(action: "run", exactMatch: Name("edge"));'),
])
def test_unrelated_evidence_is_not_pooled(query, body):
    assert 'res://' not in lookup(query, 'class Menu { ' + body + ' }')


def test_multiline_clip_and_jump_priorities():
    cs = '''class Player : CharacterBody3D {
    bool GrabLedgeInSwim() => Position.Y > 2;
    bool Test() {
        if (!IsOnFloor() && edge.IsColliding())
            return Input.IsActionPressed("grip");
        return false;
    }
    void UseLadder() {
        Velocity = direction * climbSpeed;
        anim.Play(
            "ladder_climb");
    }
}'''
    air = lookup('grab ledge midair', cs)
    assert air.index('Main.cs:3 Test') < air.index('Main.cs:2 GrabLedgeInSwim')
    assert 'L4: if (!IsOnFloor()' in air and 'L5: return Input' in air
    control = lookup('climb ladder', cs)
    assert 'L9: Velocity' in control and 'ladder_climb' not in control
    clip = lookup('ladder climb animation', cs)
    assert 'Main.cs:8 UseLadder' in clip and 'L11: "ladder_climb"' in clip


def test_mixed_budget_incomplete_and_no_parser(monkeypatch):
    cs = 'class Player {\n#if TOOLS\nvoid SavePoses() { file.StoreVar(poses); }\n#endif\n}'
    gd = ('library.gd', 'func save_poses():\n    file.store_var(poses)')
    text = lookup('save poses', cs, gd, ('incomplete.cs','class X { void SavePoses('), budget=400)
    assert 'Main.cs:3 SavePoses' in text and 'library.gd:1 save_poses' in text
    assert 'только часть' in text and '#if' in text and 'incomplete.cs' not in text and len(text) <= 400
    tiny = lookup('save poses', cs, *((f'{i}.cs', cs) for i in range(12)), budget=0)
    assert 'не все' in tiny and len(tiny) <= 400
    monkeypatch.setitem(sys.modules, 'tree_sitter_c_sharp', None)
    partial = lookup('save poses', cs, gd)
    assert 'только часть' in partial and 'library.gd' in partial and 'Main.cs' not in partial


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / 'game'
    root.mkdir()
    (root / 'project.godot').write_text('config_version=5\n')
    with isolated_activation():
        agent = headless_agent(root, tmp_path / 'state')

        def ask(query, budget=8000):
            result = agent.call('ask', dict(query=query, budget_chars=budget))
            assert result['ok'], result
            assert len(result['result']) <= max(400, budget)
            return result['result']
        yield root, ask


def test_exact_overloads_callers_and_file_queries(project):
    root, ask = project
    (root / 'Grid.cs').write_bytes('''partial class Grid {
    public int Combine(int x) => x;
    public string Combine(string x) => x;
    public int GetTotal() => Combine(2);
}
'''.replace('\n','\r\n').encode('utf-8-sig'))
    (root / 'caller.gd').write_text('func run(grid):\n    grid.Combine(5)\n')
    (root / 'Fake.cs').write_text('class Fake { string log = "Combine(3)"; } // Combine()')
    text = ask('Combine')
    assert 'res://Grid.cs:2' in text and 'res://Grid.cs:3' in text
    assert 'int Combine(int x)' in text and 'string Combine(string x)' in text
    assert 'res://Grid.cs:4' in text and 'res://caller.gd:2' in text
    assert 'Fake.cs' not in text and 'перегруз' in text.lower()
    for query in ('Grid.cs', 'res://Grid.cs'):
        card = ask(query, 400)
        assert 'res://Grid.cs' in card and 'Combine' in card and 'GetTotal' in card, card
    for query in ('Grid.Combine', 'Combine()', 'где вызывают Combine?'):
        assert 'res://Grid.cs:2' in ask(query)


def test_visibility_freshness_and_partial_coverage(project):
    root, ask = project
    for folder in ('.godot','addons/other','.agent_history','bin','obj'):
        (root / folder).mkdir(parents=True)
        (root / folder / 'Hidden.cs').write_text('class Hidden { void SavePoses() => Store(); }')
    p = root / 'Lib.CS'
    p.write_text('class Lib { void SavePoses() => Store(); }')
    assert 'res://Lib.CS:1' in ask('save poses') and 'Hidden' not in ask('SavePoses')
    st = p.stat()
    p.write_bytes(p.read_bytes().replace(b'SavePoses', b'SaveNotes'))
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert 'res://' not in ask('save poses') and 'Lib.CS:1' in ask('SaveNotes')
    p = p.rename(root / 'Other.cs')
    assert 'Other.cs:1' in ask('SaveNotes') and 'Lib.CS' not in ask('SaveNotes')
    p.unlink()
    assert 'Other.cs:1' not in ask('SaveNotes')
    (root / 'Large.cs').write_text('class Large { void SavePoses() => Store(); }' + ' ' * 200001)
    assert 'только часть' in ask('save poses') and 'Large.cs:1' not in ask('save poses')
    assert 'только часть' in ask('SavePoses')


def test_reference_scope_budget_and_incomplete_sources(project):
    root, ask = project
    (root / 'Broken.cs').write_text('class Unfinished { void BrokenMethod(\n')
    assert 'только часть' in ask('BrokenMethod')
    (root / 'A.cs').write_text('''class A {
        const string Label = "irrelevant initializer";
        void OnGrab() {}
        void Next() { OnGrab(); }
    }''')
    (root / 'B.cs').write_text('class B { void OnGrab() {} void Run() { OnGrab(); } }')
    (root / 'Calls.cs').write_text('class Calls { void Run(B b, A a) {\n b.OnGrab();\n a.OnGrab();\n} }')
    (root / 'A.gd').write_text('func run(a):\n    var method = a.OnGrab\n    a.OnGrab()\n')
    result = ask('A.OnGrab')
    assert 'res://A.cs:3' in result and 'res://A.cs:4' in result and 'B.cs' not in result
    assert 'res://A.gd:3' in result and 'A.gd:2' not in result
    assert 'Calls.cs:3' in result and 'Calls.cs:2' not in result
    assert 'irrelevant initializer' not in ask('Label')
    assert 'B.cs' in ask('Where is OnGrab called?')
    (root / 'Other.cs').write_text('class Other {\n' + '    void Act() {}\n' * 30 + '}')
    small = ask('Other.cs', 400)
    assert 'не все' in small and len(small) <= 400


def test_unreadable_csharp_does_not_hide_native_file_and_symbol_cards(project):
    root, ask = project
    (root / 'caller.gd').write_text('func Other():\n    return 32\n')
    expected = {q: ask(q) for q in ('res://caller.gd', 'caller.gd', 'Other')}
    assert 'MAP (' in expected['Other']
    (root / 'Large.cs').write_text(' ' * 200001)
    for q, text in expected.items():
        assert ask(q) == text


def test_only_requested_csharp_sources_are_read(project, monkeypatch):
    from python.substrate.fs.godot_io import GodotFiles
    root, ask = project
    calls = []
    read = GodotFiles.read_raw

    def record(self, rel):
        if rel.lower().endswith('.cs'):
            calls.append(rel)
        return read(self, rel)

    monkeypatch.setattr(GodotFiles, 'read_raw', record)
    for rel in ('A.cs', 'sub/B.cs', 'obj/C.cs', 'sub/BIN/D.cs', '.cache/H.cs', 'addons/q/R.cs'):
        path = root / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text('class Actor { void GrabLedge() => MoveAndSlide(); }')
    assert 'GrabLedge' in ask('res://sub/B.cs')
    assert calls == ['sub/B.cs']
    calls.clear()
    assert 'A.cs:1' in ask('ledge grab')
    assert sorted(calls) == ['A.cs', 'sub/B.cs']
    calls.clear()
    ask('res://project.godot')
    assert not calls


def test_caller_limit_applies_after_later_competing_types_are_known(project, monkeypatch):
    from python.substrate.fs.godot_io import GodotFiles
    root, ask = project
    (root / 'Calls.cs').write_text('class C { void Run(B b, A a) {\n' + 'b.Tick();\n' * 50 + 'a.Tick();\n} }')
    (root / 'Types.cs').write_text('class A { public void Tick() {} } class B { public void Tick() {} }')
    reads = []
    read = GodotFiles.read_raw

    def record(self, rel):
        if rel.endswith('.cs'):
            reads.append(rel)
        return read(self, rel)

    monkeypatch.setattr(GodotFiles, 'read_raw', record)
    result = ask('A.Tick')
    assert reads == ['Calls.cs', 'Types.cs']
    assert 'Calls.cs:52' in result and 'b.Tick' not in result and 'не все' not in result
    assert 'не все' in ask('Tick')
