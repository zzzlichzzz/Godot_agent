"""Project IO through fs seams; no local scene/script parsing or writes."""
import errno
from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel
from . import reports, settings


def call(tool,args,ctx):
    if tool!='scene_deps':
        raise AppError('unknown_tool','модуль scene_model.scene_deps не владеет этим инструментом')
    path=str(args.get('path') or '').strip();value=path.removeprefix('res://');rel=normalize_rel(value)
    if rel is None or '://' in value:
        message='Путь вне проекта отклонен: %s'%path if value.startswith('..') else 'путь вне проекта'
        raise AppError('invalid_input',message)
    reason=ctx.path_policy.deny_reason(rel)
    if reason:
        raise AppError('denied',reason)
    if rel.lower().endswith('.cs'):
        raise AppError('invalid_input','C#-скрипты .cs здесь не анализируются: %s'%path)
    graph = args.get('graph', False)
    if not isinstance(graph, bool) or graph and (
            not rel.lower().endswith(('.gd', '.tscn')) or len(rel) > settings.GRAPH_PATH_CHARS):
        raise AppError('invalid_input', 'Для graph=true нужен путь к .gd или .tscn до 1024 символов.')
    fs=ctx.port('fs')
    try:
        raw=reports.read(fs,rel)
    except FileNotFoundError:
        raise AppError('not_found','Файл не найден: %s'%path) from None
    except PermissionError:
        raise AppError('denied','путь недоступен для безопасного чтения') from None
    except OSError as exc:
        message='файл больше лимита чтения' if exc.errno==errno.EFBIG else 'файл недоступен для чтения'
        raise AppError('invalid_input',message) from None
    if not rel.lower().endswith(('.gd','.tscn','.scn')):
        raise AppError('invalid_input','list_scene работает только со сценами .tscn: %s'%path)
    result = reports.handlers(fs, ctx.path_policy, path, rel, raw)
    if graph:
        result['graph'] = reports.trace(fs, ctx.path_policy, rel, raw)
    return result
