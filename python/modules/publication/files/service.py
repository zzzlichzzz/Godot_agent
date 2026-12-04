"""Declared internal publication port; the only executor is the existing funnel."""
from base64 import b64decode, b64encode
from contextlib import contextmanager
from hashlib import sha256
import errno
import re
import time
from python.kernel.approval import policy_snapshot
from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.paths import normalize_rel
from python.kernel.write_plan import Step, WritePlan, canonical_json
from python.kernel import wal_log as plan_log


def fail(message, kind='invalid_input'):
    raise AppError(kind, message)


@contextmanager
def locked(ctx):
    lock = ctx.port('lock')
    if not lock.acquire():
        fail('Проект занят другой файловой транзакцией.', 'conflict')
    try:
        yield
    finally:
        lock.release()


def path(ctx, target):
    rel = ctx.port('file_plan_funnel').rel_of(target)
    if normalize_rel(rel)!=rel:
        fail('Ожидается нормализованный res://-путь.')
    return ctx.port('file_plan_funnel').guard_path(ctx, rel)


def owned(ctx, plan_id, digest, owner):
    if not isinstance(plan_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', plan_id):
        fail('Неверный ID файлового плана.')
    entries = ctx.port('journal').read(plan_id)
    prepared = next((r for r in entries if r.get('state')=='PREPARED'), None)
    if not prepared:
        fail('Файловый план не найден.', 'not_found')
    detail, plan = prepared['detail'], prepared['plan']
    if detail.get('owner')!=owner or detail.get('policy')!=policy_snapshot(ctx.path_policy):
        fail('План принадлежит другому владельцу или политике.', 'denied')
    if plan['digest']!=digest:
        fail('Digest показанного плана изменился.', 'stale_plan')
    return entries, prepared


def manifest(prepared):
    plan, detail = prepared['plan'], prepared['detail']
    return dict(plan_id=plan['plan_id'],digest=plan['digest'],files=[dict(path=p,**{
        k:v for k,v in data.items() if k!='before_b64'}) for p,data in detail['files'].items()],
        directories=[s['target'] for s in plan['steps'] if s['op']=='mkdir'],confirm_ttl=plan['confirm_ttl'])


class FilePublication:
    """No IO/resources at construction; accepts the caller's ModuleContext."""
    check_path = staticmethod(path)

    @staticmethod
    def info(ctx, plan_id, digest, owner):
        entries, prepared = owned(ctx,plan_id,digest,owner)
        return dict(manifest(prepared),state=plan_log.state_of(entries))

    @staticmethod
    def read(ctx, target):
        rel = path(ctx, target)
        try:
            raw = ctx.port('fs').read_raw(rel)
        except OSError as error:
            if error.errno==errno.EFBIG:
                fail('Входной файл превышает существующий файловый лимит.')
            raise
        if len(raw)>READ_TEXT_MAX_BYTES:
            fail('Входной файл превышает существующий файловый лимит.')
        return raw

    @staticmethod
    def prepare(ctx, outputs, owner, request_id, validate_previous=None):
        if not isinstance(outputs, dict) or not 1<=len(outputs)<=8:
            fail('Публикация требует от одного до восьми полных файлов.')
        normalized = {target:path(ctx,target) for target in outputs}
        for raw in outputs.values():
            if not isinstance(raw, bytes) or len(raw)>READ_TEXT_MAX_BYTES:
                fail('Выходной файл превышает существующий файловый лимит.')
        if sum(map(len,outputs.values()))>16*1024*1024:
            fail('Общий размер публикации превышает 16 MiB.')
        plan_id = 'plan_'+sha256(canonical_json([owner['identity'],request_id]).encode()).hexdigest()[:32]
        fingerprint = sha256(canonical_json([owner,{p:sha256(b).hexdigest() for p,b in outputs.items()}]).encode()).hexdigest()
        journal, writer = ctx.port('journal'), ctx.port('writer')
        with locked(ctx):
            existing = journal.read(plan_id)
            if existing:
                prepared = next(r for r in existing if r['state']=='PREPARED')
                if prepared['detail'].get('input_hash')!=fingerprint:
                    fail('Request ID уже связан с другой публикацией.', 'conflict')
                return manifest(prepared)
            expected, steps, directories, previews = {}, [], set(), {}
            for target, rel in normalized.items():
                parts = rel.split('/')
                for end in range(1,len(parts)):
                    parent = '/'.join(parts[:end])
                    ctx.port('file_plan_funnel').guard_path(ctx,parent)
                    if not writer.exists(parent):
                        directories.add('res://'+parent)
                    elif not writer.is_dir(parent):
                        fail('Parent публикации не является каталогом.', 'conflict')
                exists = writer.exists(rel)
                if exists and not writer.is_file(rel):
                    fail('Цель публикации не является файлом.', 'conflict')
                before = FilePublication.read(ctx,target) if exists else b''
                if validate_previous and exists:
                    validate_previous(target,before)
                after = outputs[target]
                expected[target] = sha256(before).hexdigest() if exists else ''
                try:
                    text = after.decode('utf-8')
                except UnicodeError:
                    text = None
                payload = (dict(text=text,newline='lf') if not exists and text is not None
                           else dict(bytes_b64=b64encode(after).decode('ascii')))
                steps.append(Step('replace_raw' if exists else 'create',target,payload,expected[target],
                                  'restore' if exists else 'delete'))
                previews[target] = dict(action='replace' if exists else 'create',before_sha256=expected[target],
                    after_sha256=sha256(after).hexdigest(),before_bytes=len(before),after_bytes=len(after),
                    before_b64=b64encode(before).decode('ascii'))
            folder_steps = [Step('mkdir',p,{},'','rmdir') for p in sorted(directories,key=lambda p:(p.count('/'),p))]
            expected.update({p:'' for p in directories})
            steps = tuple(folder_steps+steps)
            digest = sha256(canonical_json([fingerprint,[s.as_dict() for s in steps],expected]).encode()).hexdigest()
            plan = WritePlan(plan_id,digest,steps,expected).as_dict()
            ctx.port('file_plan_funnel').preflight(ctx,plan)
            detail = dict(tool='file_publication',owner=owner,policy=policy_snapshot(ctx.path_policy),
                          requires_confirmation=True,created_epoch=time.time(),input_hash=fingerprint,files=previews)
            journal.write_prepared(plan,detail)
            return manifest(dict(plan=plan,detail=detail))

    @staticmethod
    def preview(ctx, plan_id, digest, owner, target, side, offset, limit=32768):
        _, prepared = owned(ctx,plan_id,digest,owner)
        if (target not in prepared['detail']['files'] or side not in ('before','after')
                or type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=32768):
            fail('Неверная страница полного preview.')
        if side=='before':
            raw = b64decode(prepared['detail']['files'][target]['before_b64'],validate=True)
        else:
            step = next(s for s in prepared['plan']['steps'] if s['target']==target)
            raw = (b64decode(step['payload']['bytes_b64'],validate=True) if 'bytes_b64' in step['payload']
                   else step['payload']['text'].encode('utf-8'))
        end = min(len(raw),offset+limit)
        return dict(bytes_b64=b64encode(raw[offset:end]).decode('ascii'),total_bytes=len(raw),
                    next_offset=end if end<len(raw) else None)

    @staticmethod
    def confirm(ctx, plan_id, digest, owner, approved):
        if type(approved) is not bool:
            fail('Требуется явное решение пользователя.')
        with locked(ctx):
            entries, prepared = owned(ctx,plan_id,digest,owner)
            if not approved and any(r.get('state')=='EXPIRED' and r.get('reason')=='user_rejected' for r in entries):
                return dict(state='REJECTED',files_count=0)
            decision = plan_log.decide_apply(entries,digest,prepared['detail']['created_epoch'],time.time())
            if 'reuse' in decision:
                if not approved:
                    fail('План уже применён; используйте отдельный rollback.', 'conflict')
                return dict(decision['reuse']['result'],state='COMMITTED')
            journal = ctx.port('journal')
            if not approved:
                journal.append(plan_id,dict(state='EXPIRED',reason='user_rejected'))
                return dict(state='REJECTED',files_count=0)
            journal.append(plan_id,dict(state='USER_CONFIRMED',approved=True,digest=digest))
        return dict(ctx.call_tool('write_apply',dict(plan_id=plan_id,digest=digest)),state='COMMITTED')

    @staticmethod
    def rollback(ctx, plan_id, digest, owner):
        entries, _ = owned(ctx,plan_id,digest,owner)
        committed = plan_log.committed_entry(entries)
        if not committed:
            fail('У плана нет завершённой записи.', 'conflict')
        result = ctx.call_tool('write_rollback',dict(entry_id=committed['result']['entry_id']))
        return dict(state='ROLLED_BACK',result=result)


def build_publication(_fs):
    return FilePublication()
