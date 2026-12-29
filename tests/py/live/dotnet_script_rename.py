"""Explicit .NET profile: Godot 4.8 .NET release metadata and system SDK 10 required."""
import pytest

from python.kernel.errors import AppError
from python.substrate.engine.csharp_rename import rename_type
from tests.py.panel_tf.conftest import http_client, isolated_chat_native_generation, extra_aliases
from tests.py.security.test_csharp_transfer import RENAME, SCRIPT, populate, judged
from tests.py.transfer_t1.test_write import client, physical


pytestmark = pytest.mark.needs_live


def test_partial_class_constructors_and_qualified_references_in_panel(http_client):
    http, agent, project, _, headers = http_client
    populate(project)
    script = SCRIPT.replace(b'public Hero()', '/* 🚀 */ public Hero()'.encode())
    (project / 'Scripts/Hero.cs').write_bytes(script)
    (project / 'Uses.cs').write_bytes(b'''using Mine = global::Hero;
using Foreign = Other.Hero;
using Zone = Other;
class Uses {
    Mine F() => new Mine();
    Hero G() => new Hero();
    int H() => global::Hero.Id + Mine.Id + Other.Hero.Id + Zone::Hero.Id + Foreign.Id;
    string I(int Hero) => nameof(Hero) + typeof(global::Hero).Name;
}
namespace Other { public class Hero { public static int Id => 2; } }
''')
    (project / 'Untouched.cs').write_bytes(b'class Unrelated { Other.Hero H => new Other.Hero(); }')
    before = physical(project)
    expected = before.copy()
    expected['Scripts/Champion.cs.uid'] = expected.pop('Scripts/Hero.cs.uid')
    expected['Scripts/Champion.cs'] = expected.pop('Scripts/Hero.cs').replace(
        b'Hero', b'Champion').replace(b'// Champion', b'// Hero')
    expected['Scripts/Extra.cs'] = expected['Scripts/Extra.cs'].replace(b'Hero', b'Champion')
    expected['Uses.cs'] = expected['Uses.cs'].replace(b'global::Hero', b'global::Champion').replace(
        b'Hero G() => new Hero()', b'Champion G() => new Champion()')
    for name in ('Main.tscn', 'caller.gd', 'Caller.cs'):
        expected[name] = expected[name].replace(b'Scripts/Hero.cs', b'Scripts/Champion.cs')
    assert judged(agent, RENAME)['acceptable']
    args = dict(old_path=RENAME['old_path'], new_path=RENAME['new_path'], update_references=True)
    prefix = '/project/refactor/file/'
    result = http.post(prefix + 'preview', json=args, headers=headers)
    assert result.status_code == 200 and physical(project) == before, result.get_json()
    diffs = result.json['preview']['diffs']
    assert {r['path'][6:]: r['after'] for r in diffs} == {
        p: expected[p].decode() if p in expected else None
        for p in before.keys() | expected.keys() if before.get(p) != expected.get(p)}
    assert len(diffs) == len({r['path'] for r in diffs})
    applied = http.post(prefix + 'apply', json=args, headers=headers)
    assert applied.status_code == 200 and physical(project) == expected, applied.get_json()
    undo = dict(entry_id=applied.json['entry_id'])
    assert http.post('/chat/rollback/preview', json=undo, headers=headers).json['blocked'] is False
    assert http.post('/chat/rollback', json=undo, headers=headers).status_code == 200
    assert physical(project) == before


@pytest.mark.parametrize('source,extra,name', [
    ('public partial class Other : Node {}', '', 'Champion'),
    ('public partial class Hero {}', '', 'Champion'),
    ('public partial class Hero : Node {}', 'class Champion {}', 'Champion'),
    ('public partial class Hero : Node {}', 'class C { Missing x; }', 'Champion'),
    ('public partial class Hero : Node {}', '#if TOOLS\nclass C { Hero h; }\n#endif', 'Champion'),
    ('public partial class Hero : Node {}', '', 'class'),
    ('public partial class Hero : Node {}', '', 'record'),
    ('[GlobalClass] public partial class Hero : Node {}', '', 'Champion'),
    ('public partial class Hero : Node {}', 'class C { string type = "Hero"; }', 'Champion'),
    ('public partial class Hero : Node {}', 'class C { @Hero value; }', 'Champion'),
], ids=['wrong-type', 'not-node', 'occupied', 'compile-error', 'directive', 'keyword',
        'contextual-keyword', 'global-class', 'type-string', 'escaped-reference'])
def test_unverified_class_never_falls_back_to_text_replacement(source, extra, name):
    texts = {'Hero.cs': 'using Godot; ' + source, 'More.cs': extra}
    with pytest.raises(AppError) as failure:
        rename_type(texts, 'Hero.cs', name + '.cs')
    assert failure.value.kind == 'invalid_input' and 'Roslyn' in str(failure.value)
