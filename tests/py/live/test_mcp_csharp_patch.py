"""Text-only C# edits through the source and installed MCP servers."""
import pytest

from .test_mcp_feedback import call, mcp, ok
from .test_scene_plan_plugins import physical


pytestmark = pytest.mark.needs_live


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed'])
def test_csharp_patch_in_mixed_project(mcp, tmp_path):
    client, project = mcp
    client.rpc('initialize')
    uri = 'res://Motor.CS'
    script = project / 'Motor.CS'
    (project / 'actor.gd').write_bytes(b'extends Node\r\n# motor.Step()\r\n')
    original = ('// Шаг\r\nclass Motor {\r\n    int score = 111;\n'
                '    void Step() {\r\n        score++;\r\n    }\n}\r\n').encode('utf-8-sig')
    script.write_bytes(original)
    before = physical(project)
    ambiguous = call(client, 'assistant_plan', action=dict(
        action='patch_file', path=uri, search='11', replace='22'))
    assert not ambiguous['ok'] and ambiguous['kind'] == 'invalid_input'
    assert ambiguous['details'] == {'path': uri, 'match_count': 2}
    assert physical(project) == before and not list((tmp_path / 'state').rglob('plan_*.jsonl'))

    operation = dict(path=uri, search='void Step() {\n        score++;',
                     replace='void Advance() {\n        score += 2;')
    expected = original.replace(b'void Step() {\r\n        score++;',
                                b'void Advance() {\r\n        score += 2;')

    def preview():
        plan = ok(client, 'assistant_plan', operations=[dict(patch_file=operation)])
        assert plan['state'] == 'PREPARED' and physical(project) == before
        assert plan['diffs'] == [dict(path=uri, before=original.decode(), after=expected.decode())]
        journal = next((tmp_path / 'state').rglob(plan['plan_id'] + '.jsonl'))
        assert journal.stat().st_size > 0
        return dict(plan_id=plan['plan_id'], digest=plan['digest'])

    declined = preview()
    assert ok(client, 'assistant_confirm', **declined, approved=False)['state'] == 'REJECTED'
    assert physical(project) == before
    stale = preview()
    script.write_bytes(original.removeprefix(b'\xef\xbb\xbf'))
    changed = physical(project)
    assert call(client, 'assistant_confirm', **stale, approved=True)['kind'] == 'stale_plan'
    assert physical(project) == changed
    script.write_bytes(original)
    pending = preview()
    receipt = ok(client, 'assistant_confirm', **pending, approved=True)
    assert receipt['state'] == 'COMMITTED' and physical(project) == {**before, 'Motor.CS': expected}
    undo = dict(plan_id=pending['plan_id'], entry_id=receipt['entry_id'])
    script.write_bytes(expected + b'// external\n')
    changed = physical(project)
    assert call(client, 'assistant_rollback', **undo)['kind'] == 'conflict'
    assert physical(project) == changed
    script.write_bytes(expected)
    assert ok(client, 'assistant_rollback', **undo)['state'] == 'ROLLED_BACK'
    assert physical(project) == before
