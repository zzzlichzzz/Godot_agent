"""Native scene tuple / script notes, named read-only projection."""
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.tool_spec import ToolSpec
from .settings import GRAPH_BYTES, GRAPH_EDGES, GRAPH_FILES, GRAPH_PATH_CHARS, PROJECT_SCAN_MAX_BYTES


def _object(properties, optional=None):
    return {'type':'object','properties':{**properties, **(optional or {})},
            'required':list(properties),'additionalProperties':False}


_STRINGS={'type':'array','items':{'type':'string'}}
_LOCATION = {'source': {'type': 'string', 'maxLength': GRAPH_PATH_CHARS + 6},
             'line': {'type': 'integer', 'minimum': 1}}
_STOP = ['edge_limit', 'file_too_large', 'invalid', 'byte_limit']
_EDGE = _object({**_LOCATION, 'kind': {'type': 'string'},
                 'target': {'type': ['string', 'null'], 'maxLength': GRAPH_PATH_CHARS + 6},
                 'status': {'type': 'string', 'enum': [
                     'followed', 'shared', 'cycle', 'dynamic', 'uid', 'unsupported', 'denied',
                     'not_found', 'unavailable', 'parser_unavailable', 'file_limit', 'path_limit',
                     'byte_limit', 'file_too_large', 'invalid']}})
_GRAPH = _object({'complete': {'type': 'boolean'},
                  'edges': {'type': 'array', 'maxItems': GRAPH_EDGES, 'items': _EDGE},
                  'stops': {'type': 'array', 'maxItems': 1, 'items': _object({
                      **_LOCATION, 'reason': {'type': 'string', 'enum': _STOP}})}})
SCENE_DEPS=ToolSpec(
    name='scene_deps',
    description=('Анализ неподключённых _on_*: .tscn/.scn возвращает предложенный text, added '
                 'и notes; .gd возвращает text=null, added=[], notes. Скан .gd/.tscn до 512 KiB на файл; '
                 'основной/привязанный скрипт — max_file_bytes. Без записи и запуска кода. '
                 'Для .tscn и .gd graph=true добавляет статические связи .tscn/.tres/.gd/.cs '
                 '(source, line, kind, target, status). Проверяйте graph.complete, edges и stops. '
                 f'Обход: до {GRAPH_FILES} файлов по 512 KiB, {GRAPH_BYTES} байт разбора, {GRAPH_EDGES} связей.'),
    args=_object({'path':{'type':'string'}}, {'graph': {'type': 'boolean'}}),
    result=_object({'text':{'type':['string','null']},'added':_STRINGS,'notes':_STRINGS}, {'graph': _GRAPH}),
    effects='read',idempotent=True,cost='heavy',availability='*',
    errors=('invalid_input','not_found','denied'),
    limits={'max_file_bytes':READ_TEXT_MAX_BYTES,'project_scan_max_file_bytes':PROJECT_SCAN_MAX_BYTES})
TOOLS=(SCENE_DEPS,)
