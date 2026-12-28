"""Receipt-bound staged preparation. No gateway sends and no project effects here."""
import json
from python.kernel.approval import policy_snapshot
from python.kernel.errors import AppError
from ..domain.core import require_owned, plan_digest, timestamp, validate_id
from ..domain.packages import paths, stage_manifest
from .package_guards import capture, sha, verify, post_state
from .stage import prepare


def gateway_of(ctx):
    try:return ctx.port('interactive_gateway')
    except AppError as error:
        if error.kind!='unavailable':raise
        return ctx.port('chat_gateway')


def chat(ctx):
    gateway=gateway_of(ctx)
    selected=getattr(gateway,'selected_chat_id',lambda:None)()
    return selected or getattr(gateway,'current_chat_id',lambda:(getattr(gateway,'_record',None) or {}).get('id'))()


def stopped(ctx,package):
    # A rollback of any stage closes the tail, even if its former post-state
    # is later restored byte-for-byte. Inspect the ordinary durable WAL so
    # direct write_rollback and interrupted rollback have the same semantics.
    journal=ctx.port('journal')
    return any(r.get('state') in ('PACKAGE_STOPPED','PACKAGE_FINISHED','ROLLING_BACK','ROLLED_BACK')
               for plan_id in package['ids'] for r in journal.read(plan_id))


def validate(ctx,prepared):
    detail=prepared['detail'];package=detail.get('package')
    if package is None:return
    plan=prepared['plan']
    if (detail['policy']!=policy_snapshot(ctx.path_policy) or package['chat_id']!=chat(ctx)):
        raise AppError('denied','Пакет принадлежит другому проекту, политике или чату.')
    if (plan['digest']!=plan_digest(detail['action'],detail['policy'],plan['steps'],plan['expected'],package)
            or plan['plan_id']!=package['ids'][package['index']]):
        raise AppError('stale_plan','Неизменяемый состав смешанного пакета изменился.')
    if stopped(ctx,package):raise AppError('conflict','Смешанный пакет уже закрыт.')


def stop(ctx,prepared,reason):
    package=prepared.get('detail',{}).get('package')
    if package is not None:
        ctx.port('journal').append(package['ids'][0],dict(state='PACKAGE_STOPPED',reason=reason))


def next_preview(ctx,package):
    for index in range(package['index'],len(package['stages'])):
        package=dict(package,index=index,guards=dict(package['guards']))
        action=package['stages'][index]
        checked=ctx.call_tool('judge',{'full_text':'```agent_action\n'+json.dumps(action,ensure_ascii=False)+'\n```\n===DONE==='})
        if not checked['acceptable'] or checked.get('action')!=action:
            raise AppError('invalid_input','Смешанный пакет остановлен: следующая стадия не прошла проверку проекта.')
        preview=prepare(action,ctx,package=package,plan_id=package['ids'][index])
        if preview['state']=='PREPARED':return preview,action
    return preview,None


def start(stages,ctx):
    lock=ctx.port('lock')
    if not lock.acquire():raise AppError('conflict','проект занят')
    try:
        originals=capture(ctx,paths(stages)|{'res://project.godot'})
        package=dict(stages=stages,ids=[ctx.ids('plan') for _ in stages],index=0,
                     chat_id=chat(ctx),guards={path:sha(raw) for path,raw in originals.items()})
        preview,_=next_preview(ctx,package)
        return preview
    finally:lock.release()


def pending(prepared):
    plan=prepared['plan'];detail=prepared['detail'];package=detail['package']
    return dict(state='PREPARED',plan_id=plan['plan_id'],digest=plan['digest'],diffs=detail['diffs'],
                steps_count=len(plan['steps']),confirm_ttl=plan['confirm_ttl'],warnings=detail['warnings'],
                batch=dict(id=package['ids'][0],index=package['index']+1,total=len(package['stages']),
                           stages=stage_manifest(package['stages'])))


def finished():
    return dict(state='final',text='Пакет завершён: все предложенные стадии применены или уже соответствуют файлам. '
                'Запуск игры и её поведение не проверены; это не подтверждение выполнения требований вне пакета.',
                action=None,plan=None,turns_used=1)


def advance(after,ctx):
    validate_id(after['plan_id'])
    if not after['entry_id'].startswith(after['plan_id']+'#'):
        raise AppError('invalid_input','Квитанция не принадлежит плану.')
    lock=ctx.port('lock')
    if not lock.acquire():raise AppError('conflict','проект занят')
    try:
        journal=ctx.port('journal');entries=journal.read(after['plan_id']);prepared=require_owned(entries)
        if 'package' not in prepared['detail']:raise AppError('conflict','План не содержит смешанного пакета.')
        validate(ctx,prepared);package=prepared['detail']['package']
        last=next((r for r in reversed(entries) if r.get('state') in
                  ('PREPARED','EXPIRED','APPLYING','COMMITTED','ROLLING_BACK','ROLLED_BACK')),None)
        if not last or last['state']!='COMMITTED' or last.get('entry_id')!=after['entry_id']:
            raise AppError('conflict','Для продолжения нужна действующая COMMITTED-квитанция этой стадии.')
        if after.get('stop'):
            stop(ctx,prepared,'user_stopped')
            return dict(finished(),text='Смешанный пакет остановлен. Ранее подтверждённые изменения сохранены.')
        index=package['index']+1
        # A no-op may have skipped one or more predetermined stage IDs. Reuse
        # the first actual successor, and reject old-receipt replay without
        # cancelling a legitimate, already advanced tail.
        following=next((rows for pid in package['ids'][index:] if (rows:=journal.read(pid))),None)
        if following:
            saved=require_owned(following);validate(ctx,saved)
            if any(r.get('state') in ('EXPIRED','USER_CONFIRMED','APPLYING','COMMITTED','ROLLING_BACK','ROLLED_BACK') for r in following):
                raise AppError('conflict','Следующая стадия уже закрыта или подтверждена.')
        try:
            if timestamp(ctx.clock.now_iso())-prepared['detail']['created_at']>prepared['plan']['confirm_ttl']:
                raise AppError('conflict','Срок продолжения смешанного пакета истёк.')
            guards=post_state(package,entries,after['entry_id']);verify(ctx,guards)
            if index==len(package['stages']):
                journal.append(package['ids'][0],dict(state='PACKAGE_FINISHED'))
                return finished()
            if following:
                verify(ctx,saved['plan']['expected'])
                preview=pending(saved);action=saved['detail']['action']
            else:
                preview,action=next_preview(ctx,dict(package,index=index,guards=guards))
            if action is None:
                journal.append(package['ids'][0],dict(state='PACKAGE_FINISHED'))
                return finished()
            return dict(state='pending_confirmation',text=f"Пакет: стадия {preview['batch']['index']} из {preview['batch']['total']}. Требуется отдельное подтверждение.",
                        action=action,plan=preview,turns_used=1)
        except AppError:
            stop(ctx,prepared,'progression_refused');raise
    finally:lock.release()
