"""Describe the two NodePath meanings without changing or guessing either one."""
from python.channels.mcp.server import McpServer
from python.modules.assistant.shared.prompts import PREVIEW_GUIDE
from python.modules.assistant.write.domain.native_schema import VARIANT
from python.substrate.engine.native_refusals import explanation


def test_node_port_failure_does_not_claim_its_property_is_missing():
    code, message = explanation('edit_scene', 'invalid_target')
    assert code == 'invalid_target' and 'GeneratedWorld/TerrainEdits' in message
    assert 'от корня' in message and 'свойство или его владелец' not in message
    assert explanation('edit_resource', 'invalid_target')[1] != message
    assert explanation('edit_scene', 'property_missing')[1] != message
    assert explanation('edit_scene', 'UNTRUSTED_CANARY')[0] == 'native_refusal'


def test_guidance_distinguishes_ports_from_plain_nodepath_values():
    guide = McpServer(None).handle(dict(jsonrpc='2.0', id=1, method='initialize'))['result']['instructions']
    assert 'GeneratedWorld/TerrainEdits' in guide and 'ordinary NodePath' in guide
    assert 'GODOT_AGENT_GODOT_BIN' in guide and 'PATH' in guide
    assert 'GeneratedWorld/TerrainEdits' in PREVIEW_GUIDE and 'ordinary NodePath' in PREVIEW_GUIDE
    assert 'GeneratedWorld/TerrainEdits' in VARIANT['properties']['value']['description']
    assert 'Node' not in VARIANT['properties']['type']['enum']
