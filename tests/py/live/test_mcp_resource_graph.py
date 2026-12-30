"""Two pre-labelled graphs over the same handler, observed through real MCP."""
import json
from pathlib import Path

import pytest

from .test_mcp_feedback import call, mcp, ok, physical


pytestmark = pytest.mark.needs_live
EXAMPLES = Path(__file__).resolve().parents[3] / 'fixtures/corpus/scene_model/resource_graph.json'


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('example', ['small', 'mixed'])
def test_static_dependencies_and_old_handler_result(mcp, example):
    client, project = mcp
    case = json.loads(EXAMPLES.read_bytes())[example]
    for name, text in case['files'].items():
        dest = project / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(text.encode())
    before = physical(project)
    client.rpc('initialize', protocolVersion='2025-11-25')
    path = 'res://Main.tscn'
    original = ok(client, 'scene_deps', path=path)
    assert original['added'] == ['pressed: Button -> .._on_button_pressed']
    assert set(original) == {'added', 'notes', 'text'}
    response = ok(client, 'scene_deps', path=path, graph=True)
    graph = response.pop('graph')
    assert response == original == ok(client, 'scene_deps', path=path, graph=False)
    assert graph['complete'] == case['complete']
    assert graph['edges'] == case['edges'] and not graph['stops']
    assert 'private' not in str(graph) and 'must-not-visit' not in str(graph)
    assert call(client, 'scene_deps', path=path, graph=1)['kind'] == 'invalid_input'
    assert call(client, 'scene_deps', path='res://addons/private.tres', graph=True)['kind'] == 'denied'
    assert physical(project) == before
    if example == 'mixed':
        (project / 'absent.tres').write_bytes(b'[gd_resource type="Resource" format=3]\n[resource]\n')
        now = physical(project)
        changed = ok(client, 'scene_deps', path=path, graph=True)['graph']
        assert changed['edges'][-2] == dict(graph['edges'][-2], status='followed')
        assert physical(project) == now
