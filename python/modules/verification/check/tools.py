"""C.9 specification: read-only single-path verification, not C.8 check."""
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.tool_spec import ToolSpec

ARGS = {
    'type': 'object', 'required': ['path'], 'additionalProperties': False,
    'properties': {
        'path': {'type': 'string', 'minLength': 1},
        'kinds': {'type': 'array', 'minItems': 1,
                  'description': ('headless: только явный запрос для отдельного .gd; '
                                  'нужен GODOT_AGENT_VERIFY_HEADLESS=1 и путь к Godot.'), 'items': {
            'type': 'string', 'enum': ['gd', 'tscn', 'py', 'json', 'cfg', 'api', 'headless']}},
    },
}
RESULT = {
    'type': 'object',
    'required': ['path', 'problems', 'checked', 'auto_fixable', 'kinds', 'unavailable'],
    'additionalProperties': False,
    'properties': {
        'path': {'type': 'string', 'minLength': 1},
        'problems': {'type': 'array', 'items': {'type': 'string'}},
        'checked': {'type': 'boolean'}, 'auto_fixable': {'type': 'boolean'},
        'kinds': {'type': 'array', 'items': {'type': 'string'}},
        'unavailable': {'type': 'array', 'items': {
            'type': 'object', 'required': ['kind', 'reason'], 'additionalProperties': False,
            'properties': {'kind': {'type': 'string', 'minLength': 1},
                           'reason': {'type': 'string', 'minLength': 1}}}},
        'unchecked_reason': {'type': 'string', 'minLength': 1},
        'cache_version': {'type': 'string', 'description': 'Версия справочника при поиске базового класса в проверке api.'},
    },
}
VERIFY = ToolSpec(
    name='verify',
    description=('Статические проверки одного файла проекта; смотрите checked, kinds и unavailable. '
                 'Для api сверяйте cache_version с версией редактора. '
                 'Явный headless для автономного .gd может вызвать Godot на временной копии, если это включено локально. '
                 'При unresolved_in_isolation проверьте имя, class_name и автозагрузки в проекте: '
                 'изолированный компилятор не отличает недоступное имя от опечатки.'),
    args=ARGS, result=RESULT, effects='read', idempotent=True,
    errors=('invalid_input', 'not_found', 'denied'), availability='*', cost='cheap',
    limits={'max_file_bytes': READ_TEXT_MAX_BYTES},
)
TOOLS = (VERIFY,)
