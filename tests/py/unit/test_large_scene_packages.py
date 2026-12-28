"""Pure package-splitting invariants for oversized scene actions."""
import pytest

from python.kernel.errors import AppError
from python.modules.assistant.write.domain.packages import (
    SCENE_BATCH_LIMIT, SCENE_LIMIT, SCENE_BATCH_STAGES, paths, split, stage_manifest,
)


class Policy:
    def deny_reason(self, _):
        return None


def add(index):
    return dict(op='add_node', parent='.', name='Node%04d' % index, type='Node2D')


def scene(count, kind='create_scene'):
    value = dict(action=kind, scene='res://large.tscn', operations=[add(index) for index in range(count)])
    if kind == 'create_scene':
        value['root'] = dict(name='Root', type='Node2D')
    return value


def test_scene_split_keeps_boundary_and_exact_manifest():
    assert split(scene(SCENE_LIMIT - 1), Policy()) is None
    assert split(scene(SCENE_LIMIT), Policy()) is None

    stages = split(scene(SCENE_LIMIT + 1), Policy())
    assert [len(stage['operations']) for stage in stages] == [SCENE_LIMIT, 1]
    assert [stage['action'] for stage in stages] == ['create_scene', 'edit_scene']
    assert 'root' in stages[0] and 'root' not in stages[1]
    assert stages[0]['operations'][0] == add(0)
    assert stages[1]['operations'][0] == add(SCENE_LIMIT)
    assert stage_manifest(stages) == [
        {'index': 1, 'step': stages[0]}, {'index': 2, 'step': stages[1]}]


def test_scene_split_preserves_sequence_before_cutting():
    operations = [add(index) for index in range(SCENE_LIMIT - 1)]
    operations.extend([
        dict(op='reparent_node', node='Moved', new_parent='Container'),
        dict(op='set_node_property', node='Moved', property='visible',
             value=dict(type='bool', value=True)),
    ])
    action = dict(action='edit_scene', scene='res://large.tscn', operations=operations)
    with pytest.raises(AppError) as error:
        split(action, Policy())
    assert error.value.kind == 'invalid_input'
    assert 'старый путь' in error.value.message and error.value.hint

    operations = [add(index) for index in range(SCENE_LIMIT - 1)]
    operations.extend([
        dict(op='reparent_node', node='Moved', new_parent='Container'),
        dict(op='connect_signal', source='Moved', signal='changed', target='.', method='on_changed'),
    ])
    with pytest.raises(AppError) as error:
        split(dict(action='edit_scene', scene='res://large.tscn', operations=operations), Policy())
    assert error.value.kind == 'invalid_input' and 'старый путь' in error.value.message

    operations = [add(index) for index in range(SCENE_LIMIT - 1)]
    operations.extend([
        dict(op='reparent_node', node='Moved\\Child', new_parent='Container'),
        dict(op='set_node_property', node='Moved/Child', property='visible',
             value=dict(type='bool', value=True)),
    ])
    with pytest.raises(AppError) as error:
        split(dict(action='edit_scene', scene='res://large.tscn', operations=operations), Policy())
    assert error.value.kind == 'invalid_input' and 'старый путь' in error.value.message


def test_mixed_plan_expands_scene_stages_in_place_and_keeps_manifest_order():
    action = dict(action='plan', steps=[
        dict(action='create_file', path='res://before.txt', content='before'),
        scene(SCENE_LIMIT + 1),
        dict(action='create_file', path='res://after.txt', content='after'),
    ])

    stages = split(action, Policy())

    assert [stage['action'] for stage in stages] == [
        'transaction', 'create_scene', 'edit_scene', 'transaction']
    assert [len(stage['operations']) if 'operations' in stage else None for stage in stages] == [
        1, SCENE_LIMIT, 1, 1]
    manifest = stage_manifest(stages)
    assert [entry['index'] for entry in manifest] == [1, 2, 3, 4]
    assert [entry['step'] for entry in manifest] == stages


def test_scene_split_has_a_bounded_stage_count_and_accepts_instance_operations():
    stages = split(scene(SCENE_BATCH_LIMIT), Policy())
    assert len(stages) == SCENE_BATCH_STAGES
    assert all(len(stage['operations']) <= SCENE_LIMIT for stage in stages)

    instance = scene(SCENE_LIMIT + 1)
    instance['operations'][-1] = dict(op='instantiate_scene', parent='.', name='Packed',
                                      source_scene='res://packed.tscn')
    stages = split(instance, Policy())
    assert stages[-1]['operations'][-1]['op'] == 'instantiate_scene'

    with pytest.raises(AppError) as error:
        split(scene(SCENE_BATCH_LIMIT + 1), Policy())
    assert error.value.kind == 'invalid_input'
    assert str(SCENE_BATCH_LIMIT) in error.value.message and error.value.hint


def test_scene_package_tracks_instanced_scene_dependencies():
    action = scene(SCENE_LIMIT + 1)
    action['operations'][-1] = dict(op='instantiate_scene', parent='.', name='Packed',
                                    source_scene='res://packed.tscn')

    stages = split(action, Policy())

    assert 'res://packed.tscn' in paths(stages)
