"""PackedScene placeholders apply only to scene operations, not resource targets."""
import pytest

from python.substrate.engine.overlay_links import reference_sources


@pytest.mark.parametrize('target', [[], ['material'], ['materials', '0']])
def test_resource_property_targets_are_not_node_paths(target):
    action = dict(action='edit_resource', resource='res://material.tres', operations=[dict(
        op='set_property', target=target, property='roughness', value=dict(type='float', value=0.5))])
    assert reference_sources(action) == set()


def test_project_settings_have_no_scene_placeholders():
    action = dict(action='edit_project_settings', operations=[dict(
        op='add_input_action', name='jump', deadzone=0.2)])
    assert reference_sources(action) == set()


@pytest.mark.parametrize('kind', ['create_scene', 'edit_scene'])
@pytest.mark.parametrize('use', ['untouched', 'root-property', 'descendant-port', 'reparent'])
def test_scene_dependencies_still_distinguish_loaded_and_reference_only(kind, use):
    operations = [dict(op='instantiate_scene', parent='.', name='Actor', source_scene='res://actor.tscn')]
    if use == 'root-property':
        operations.append(dict(op='set_node_property', node='Actor', property='position',
                               value=dict(type='Vector3', value=[1, 2, 3])))
    elif use == 'descendant-port':
        operations.append(dict(op='set_node_property', node='.', property='actor',
                               value=dict(type='NodePath', value='Actor/Body')))
    elif use == 'reparent':
        operations.append(dict(op='reparent_node', node='Actor', new_parent='Container'))
    assert reference_sources(dict(action=kind, operations=operations)) == (
        {'actor.tscn'} if use == 'untouched' else set())
