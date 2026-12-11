"""PackedScene reference selection must not interpret resource chains as nodes."""
import pytest

from python.substrate.engine.overlay_links import reference_sources


@pytest.mark.parametrize('target', [[], ['material'], ['nested', 'material']])
def test_resource_property_targets_are_not_scene_node_paths(target):
    action = {'action': 'edit_resource', 'resource': 'res://sample.tres',
              'operations': [{'op': 'set_property', 'target': target,
                              'property': 'resource_name',
                              'value': {'type': 'String', 'value': 'updated'}}]}
    assert reference_sources(action) == set()


@pytest.mark.parametrize('kind', ['create_scene', 'edit_scene'])
@pytest.mark.parametrize('operation,expected', [
    (None, {'source.tscn'}),
    ({'op': 'set_node_property', 'node': 'Instance', 'property': 'name',
      'value': {'type': 'String', 'value': 'Renamed'}}, set()),
    ({'op': 'set_node_property', 'node': 'Instance/Interior', 'property': 'name',
      'value': {'type': 'String', 'value': 'Renamed'}}, set()),
    ({'op': 'set_node_property', 'node': '.', 'property': 'target',
      'value': {'type': 'NodePath', 'value': 'Instance/Interior'}}, set()),
    ({'op': 'connect_signal', 'source': '.', 'signal': 'ready',
      'target': 'Instance/Interior', 'method': 'receive'}, set()),
    ({'op': 'reparent_node', 'node': 'Instance', 'parent': 'Other'}, set()),
])
def test_scene_reference_selection_keeps_interior_and_reparent_guards(kind, operation, expected):
    operations = [{'op': 'instantiate_scene', 'source_scene': 'res://source.tscn',
                   'parent': '.', 'name': 'Instance'}]
    if operation is not None:
        operations.append(operation)
    assert reference_sources({'action': kind, 'operations': operations}) == expected
