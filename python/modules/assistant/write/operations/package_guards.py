"""Read-only post-state proofs for all declared stages; writer owns physical IO."""
import hashlib
from python.kernel.errors import AppError
from ..domain.packages import project_path


def sha(raw):
    return '' if raw is None else hashlib.sha256(raw).hexdigest()


def capture(ctx,paths):
    if len(paths)>100:raise AppError('invalid_input','Слишком много зависимостей смешанного пакета.')
    writer=ctx.port('writer');result={};size=0
    for path in sorted(paths):
        project_path(path,ctx.path_policy);rel=path[6:]
        try:
            if writer.exists(rel):
                if not writer.is_file(rel):raise AppError('denied','Зависимость пакета должна быть обычным файлом.')
                raw=writer.read_raw(rel)
            else:raw=None
        except OSError:
            raise AppError('denied','Зависимость смешанного пакета недоступна или небезопасна.') from None
        size+=len(raw or b'')
        if size>16*1024*1024:raise AppError('invalid_input','Слишком большой объём зависимостей пакета.')
        result[path]=raw
    return result


def verify(ctx,guards):
    current=capture(ctx,guards)
    if any(sha(current[path])!=expected for path,expected in guards.items()):
        raise AppError('stale_plan','Смешанный пакет остановлен: файлы изменились после предложения или подтверждения.')
    return current


def protect(ctx,files,package):
    guards=package['guards']
    for item in files:
        path=item['path'];before=sha(item['before_bytes'])
        if path in guards and guards[path]!=before:
            raise AppError('stale_plan','Зависимость пакета изменилась во время подготовки.')
        guards[path]=before
    current=verify(ctx,guards);owned={item['path'] for item in files}
    files.extend(dict(path=path,before_bytes=raw,after_bytes=raw,guard_only=True)
                 for path,raw in current.items() if path not in owned)


def post_state(package,entries,entry_id):
    result=dict(package['guards'])
    for row in entries:
        if row.get('entry_id')!=entry_id or row.get('state')!='EFFECT_INTENT' or row.get('op')=='mkdir':continue
        result[row['target']]='' if row['op']=='move' else row['applied_hash']
        if row['op']=='move':result[row['dest']]=row['applied_hash']
    return result
