"""NodePath declarations are closed values, never executable project expressions."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError
from tests.py.security.test_scene_script_isolation import fixture, request


@pytest.mark.parametrize(('declaration', 'rendered'), [
    ('@export var store: NodePath', '@export var store: NodePath = NodePath("")'),
    ('@export var store := ^""', '@export var store: NodePath = NodePath("")'),
    ('@export var store = NodePath(".")', '@export var store: NodePath = NodePath(".")'),
    ('@export var store: NodePath = ^"TerrainEdits"', '@export var store: NodePath = NodePath("TerrainEdits")'),
    ('@export var store := NodePath("GeneratedWorld/TerrainEdits")',
     '@export var store: NodePath = NodePath("GeneratedWorld/TerrainEdits")'),
    ('@export_node_path("Node") var store: NodePath = ^"TerrainEdits"',
     '@export_node_path("Node") var store: NodePath = NodePath("TerrainEdits")'),
    ('@export_node_path("Node", "Node3D")\nvar store := NodePath("TerrainEdits")',
     '@export_node_path("Node", "Node3D") var store: NodePath = NodePath("TerrainEdits")'),
])
def test_nodepath_only_emits_a_fixed_inert_declaration(tmp_path, declaration, rendered):
    adapter, project, calls = fixture(tmp_path)
    source = ('extends Node2D\n' + declaration + '\n'
              'static var canary = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n').encode()
    (project / 'game.gd').write_bytes(source)
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path') + 1])
        assert (scratch / 'game.gd').read_text('utf-8') == 'extends Node2D\n' + rendered + '\n'
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'unavailable' and len(calls) == 1
    assert (project / 'game.gd').read_bytes() == source


@pytest.mark.parametrize('declaration', [
    '@export_node_path(PRIVATE_CANARY()) var store: NodePath',
    '@export_node_path("ProjectNode") var store: NodePath',
    '@export_node_path("Resource") var store: NodePath',
    '@export_node_path("Node", "Node") var store: NodePath',
    '@export_node_path("Node"); PRIVATE_CANARY()\nvar store: NodePath',
    '@export_node_path("Node") var store: String = "TerrainEdits"',
    '@export_node_path("Node") var store: NodePath = make_path()',
    '@export_node_path("Node") var store: NodePath = ^"TerrainEdits":\n\tget: return ^"Other"',
    '@export var store: NodePath = NodePath(PRIVATE_CANARY())',
    '@export var store: NodePath = NodePath("TerrainEdits").get_as_property_path()',
    '@export var store: NodePath = NodePath("TerrainEdits"); PRIVATE_CANARY()',
    '@export var store: NodePath = ^"../TerrainEdits"',
    '@export var store: NodePath = ^"/root/TerrainEdits"',
    '@export var store: NodePath = ^"res://outside"',
    '@export var store: NodePath = ^"TerrainEdits:property"',
    '@export var store: NodePath = ^"TerrainEdits//Other"',
    '@export var store: NodePath\n@export var store: NodePath',
    'const NodePath = preload("res://parent.gd")\n@export var store: NodePath',
    'const Node = 42\n@export_node_path("Node") var store: NodePath',
    '@tool\n@export_node_path("Node") var store: NodePath',
])
def test_nodepath_unsafe_interfaces_refuse_before_engine(tmp_path, declaration):
    adapter, project, calls = fixture(tmp_path)
    (project / 'game.gd').write_text('extends Node2D\n' + declaration + '\n', encoding='utf-8')
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls
    assert 'PRIVATE_CANARY' not in str(caught.value.payload())
