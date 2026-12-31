"""Read scene summary, strict schema; only new scene.json is generated."""
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.tool_spec import ToolSpec
from .domain.core import DEFAULT_MAX_CHARS


def _object(properties, required=None):
    return {'type': 'object', 'properties': properties,
            'required': list(properties) if required is None else list(required),
            'additionalProperties': False}


_STRING = {'type': 'string'}
_NULLABLE = {'type': ['string', 'null']}
SCENE = ToolSpec(
    name='scene',
    description=('Текстовая сводка файла .tscn/.scn: узлы, скрипты, инстансы, сигналы и ресурсы. '
                 'Текст дословно повторяет describe_scene; структура возвращается полностью. '
                 'include_sources добавляет доступное происхождение инстансов, наследованных и локальных узлов '
                 'без запуска Godot; runtime-узлы запрашиваются отдельно через inspect_runtime. '
                 'truncated означает фактическую обрезку по max_chars (символы, не байты); '
                 'суффикс обрезки добавляется сверх квоты. Не запускает Godot и не пишет файлы.'),
    args={'type': 'object', 'properties': {
              'path': {'type': 'string', 'description': 'Относительный путь или res://scenes/player.tscn.'},
              'max_chars': {'type': 'integer', 'minimum': 0, 'default': DEFAULT_MAX_CHARS},
              'include_sources': {'type': 'boolean', 'default': False,
                                  'description': 'Добавить статическое происхождение узлов и статусы источников.'}},
           'required': ['path'], 'additionalProperties': False},
    result=_object({
        'text': _STRING, 'truncated': {'type': 'boolean'},
        'nodes': {'type': 'array', 'items': _object({
            'name': _STRING, 'type': _STRING, 'parent': _NULLABLE, 'path': _STRING,
            'depth': {'type': 'integer', 'minimum': 0}, 'script': _NULLABLE, 'instance': _NULLABLE,
            'source': _NULLABLE, 'origin': {'type': 'string', 'enum': ['local', 'instance', 'inherited']},
            'change': {'type': 'string', 'enum': ['none', 'override']},
            'source_status': {'type': 'string', 'enum': ['current', 'available', 'missing', 'denied',
                                                         'invalid', 'unavailable', 'ambiguous', 'limit', 'cycle']},
            'overrides': {'type': 'array', 'items': _object({
                'property': _STRING, 'value': _STRING})}},
            required=['name', 'type', 'parent', 'path', 'depth', 'script', 'instance'])},
        'connections': {'type': 'array', 'items': _object({
            'from': _STRING, 'to': _STRING, 'signal': _STRING, 'method': _STRING})},
        'resources': _object({
            'ext': {'type': 'array', 'items': _object({
                'id': _STRING, 'type': _STRING, 'path': _STRING, 'uid': _NULLABLE})},
            'sub': {'type': 'array', 'items': _object({'id': _STRING, 'type': _STRING})}}),
        'provenance': _object({
            'scene': _STRING,
            'sources': {'type': 'array', 'items': _object({
                'path': _STRING, 'status': {'type': 'string', 'enum': ['current', 'available', 'missing',
                                                                        'denied', 'invalid', 'unavailable',
                                                                        'ambiguous', 'limit', 'cycle']}})},
            'runtime': _object({
                'status': {'type': 'string', 'enum': ['separate']},
                'tool': {'type': 'string', 'enum': ['inspect_runtime']},
                'executed': {'type': 'boolean'}})}),
    }, required=['text', 'truncated', 'nodes', 'connections', 'resources']),
    effects='read', idempotent=True, errors=('invalid_input', 'not_found', 'denied'),
    availability='*', cost='cheap',
    limits={'max_file_bytes': READ_TEXT_MAX_BYTES, 'max_chars': DEFAULT_MAX_CHARS},
)
TOOLS = (SCENE,)
