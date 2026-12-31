"""C.11 by specification: read-only class API, typed legacy projection."""
from python.kernel.tool_spec import ToolSpec

ARGS = {
    'type': 'object', 'required': ['class_name'], 'additionalProperties': False,
    'properties': {'class_name': {'type': 'string', 'minLength': 1, 'maxLength': 120}},
}
RESULT = {
    'type': 'object',
    'required': ['class_name', 'found', 'cache_version', 'inherits',
                 'cache_source', 'methods', 'properties', 'signals', 'unavailable'],
    'additionalProperties': False,
    'properties': {
        'class_name': {'type': 'string', 'minLength': 1},
        'found': {'type': 'boolean'}, 'cache_version': {'type': 'string'},
        'cache_source': {'type': 'string', 'enum': [
            'active_classdb', 'project_cache', 'state_cache', 'bundled_cache', 'none']},
        'inherits': {'type': 'array', 'items': {'type': 'string'}},
        'methods': {'type': 'array', 'items': {
            'type': 'object',
            'required': ['name', 'min_args', 'max_args', 'signature'],
            'additionalProperties': False,
            'properties': {
                'name': {'type': 'string', 'minLength': 1},
                'min_args': {'type': 'integer'}, 'max_args': {'type': 'integer'},
                'signature': {'type': 'string'},
            },
        }},
        'properties': {'type': 'array', 'items': {'type': 'string'}},
        'signals': {'type': 'array', 'items': {'type': 'string'}},
        'unavailable': {'type': 'array', 'items': {
            'type': 'object', 'required': ['kind', 'reason'], 'additionalProperties': False,
            'properties': {'kind': {'type': 'string', 'minLength': 1},
                           'reason': {'type': 'string', 'minLength': 1}},
        }},
    },
}
API = ToolSpec(
    name='api',
    description=('Методы, свойства и сигналы класса Godot по цепочке наследования. Сверьте cache_version '
                 'с версией редактора; cache_source показывает active_classdb, project_cache, state_cache, '
                 'bundled_cache или none. При min_args >= 0 и max_args = -1 число аргументов сверху не ограничено; '
                 'пара -1, -1 означает неизвестную арность.'),
    args=ARGS, result=RESULT, effects='read', idempotent=True,
    errors=('invalid_input',), availability='*', cost='cheap', limits={},
)
TOOLS = (API,)
