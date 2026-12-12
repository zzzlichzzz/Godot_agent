"""One exact accepted MCP diagnostic delta; historical A2 observations stay pinned."""
from copy import deepcopy


CASE = {
    'id': 'scene_actions-unknown-op',
    'group': 'scene_actions',
    'action': {'action': 'edit_scene', 'scene': 'res://scene.tscn',
               'operations': [{'op': 'remove_node', 'node': 'A'}]},
}
RESULTS = {
    'historical': {'error': 'SceneActionError',
                   'message': 'Неизвестная структурная операция: remove_node'},
    'current': {'error': 'SceneActionError',
                'message': 'Неизвестная структурная операция: remove_node. Допустимые операции: '
                           'add_node, instantiate_scene, set_node_property, attach_script, '
                           'connect_signal, reparent_node.'},
}


def transport_diagnostic(case, observation, *, source, target):
    if source not in RESULTS or target not in RESULTS or source == target:
        raise ValueError('Unknown diagnostic revision direction')
    if case != CASE or observation.get('result') != RESULTS[source]:
        raise ValueError('Only the exact reviewed unknown-operation diagnostic may change')
    result = deepcopy(observation)
    result['result'] = deepcopy(RESULTS[target])
    return result
