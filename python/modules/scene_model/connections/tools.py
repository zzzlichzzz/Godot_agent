"""Two literal reference views, one read-only connections card."""
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.tool_spec import ToolSpec


def _object(properties, required=None):
    return {'type': 'object', 'properties': properties,
            'required': list(properties) if required is None else list(required),
            'additionalProperties': False}


_STRING = {'type': 'string'}
_NULLABLE = {'type': ['string', 'null']}
_CONFIDENCE = {'type': 'string', 'enum': ['proven', 'probable', 'missing', 'uncertain']}
_STATUS = {'type': 'string', 'enum': ['current', 'available', 'missing', 'denied',
                                      'invalid', 'unavailable', 'limit']}

_SAVED = _object({
    'from': _STRING, 'to': _STRING, 'signal': _STRING, 'method': _STRING,
    'source_scene': _STRING,
    'handler_status': {'type': 'string', 'enum': ['found', 'missing', 'unknown']},
    'handler_source': _NULLABLE,
    'confidence': _CONFIDENCE,
})
_CODE = _object({
    'source': _STRING, 'line': {'type': 'integer', 'minimum': 1},
    'from': _STRING, 'to': _STRING, 'signal': _STRING,
    'method': _NULLABLE,
    'kind': {'type': 'string', 'enum': ['connect', 'emit']},
    'confidence': {'type': 'string', 'enum': ['proven', 'probable', 'uncertain']},
})
_SOURCE = _object({'path': _STRING, 'status': _STATUS})
_ANALYSIS = _object({
    'saved': {'type': 'array', 'items': _SAVED},
    'code': {'type': 'array', 'items': _CODE},
    'sources': {'type': 'array', 'items': _SOURCE},
})

CONNECTIONS = ToolSpec(
    name='connections',
    description=('Связи .tscn/.scn: connections — raw parse_scene; text — только строки '
                 'describe_scene с <root>. Пустые атрибуты остаются в raw; display требует '
                 'signal/method. include_code добавляет статические обработчики и связи из GDScript '
                 'с источником и степенью уверенности; не запускает Godot и не пишет файлы.'),
    args={'type': 'object', 'properties': {
        'path': _STRING,
        'include_code': {'type': 'boolean', 'default': False,
                         'description': 'Проверить обработчики и статические connect/emit в связанных скриптах.'}},
          'required': ['path'], 'additionalProperties': False},
    result=_object({
        'connections': {'type': 'array', 'items': _object({
            'signal': _STRING, 'from': _STRING, 'to': _STRING, 'method': _STRING})},
        'text': _STRING,
        'analysis': _ANALYSIS,
    }, required=['connections', 'text']),
    effects='read', idempotent=True, cost='cheap', availability='*',
    errors=('invalid_input', 'not_found', 'denied'),
    limits={'max_file_bytes': READ_TEXT_MAX_BYTES})
TOOLS = (CONNECTIONS,)
