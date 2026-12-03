"""One-shot explicit text-only modeling consent, separate from ordinary reads."""
from contextlib import contextmanager
from copy import deepcopy
import secrets
import time
from flask import jsonify,request
from python.kernel.errors import AppError


def manual(session):
    authority=session.modeling_manual
    if authority is None:
        raise AppError('unavailable','Modeling workspace недоступен.')
    if not authority.matches_project(request.headers.get('X-Modeling-Project')):
        raise AppError('denied','Получатель modeling принадлежит другому проекту.')
    return authority


def register(bp,session,invoke):
    @bp.post('/modeling/context/prepare')
    def prepare():
        with session.lock:
            authority=manual(session);body=request.get_json()
            if not isinstance(body,dict) or set(body)!={'identity','expected_revision','ids','fields'}:
                raise AppError('invalid_input','Нужны identity/revision и явно выбранные ids/fields.')
            if session.pending:
                raise AppError('conflict','Сначала завершите ожидающее предложение.')
            with authority.grant():
                context=invoke('modeling_workspace',dict(action='ai_context',**body))
            if isinstance(context,tuple):return context
            recipient=session.gateway.modeling_recipient(body['identity']['chat_id'])
            ticket=secrets.token_urlsafe(24)
            scope=dict(ticket_id=ticket,draft_id='draft_'+secrets.token_hex(12),
                       context=context,recipient=recipient)
            session.modeling_context_ticket=dict(scope=scope,expires=time.monotonic()+600,approved=False)
            return jsonify(ok=True,ticket=deepcopy(scope),expires_in=600,images=False,
                disable='Отказать / отменить ход; разрешение действует только на один modeling turn.')

    @bp.post('/modeling/context/decision')
    def decision():
        with session.lock:
            manual(session);body=request.get_json();record=session.modeling_context_ticket
            if (not isinstance(body,dict) or set(body)!={'ticket_id','approved'} or
                    type(body['approved']) is not bool):
                raise AppError('invalid_input','Нужны ticket_id и явное approved.')
            if not record or record['scope']['ticket_id']!=body['ticket_id']:
                raise AppError('conflict','Запрос context уже закрыт или заменён.')
            if not body['approved']:
                session.modeling_context_ticket=None
                return jsonify(ok=True,state='REJECTED',message='Контекст не отправлен.')
            validate(session,record)
            record['approved']=True
            return jsonify(ok=True,state='APPROVED',ticket_id=body['ticket_id'])


def validate(session,record):
    if record['expires']<=time.monotonic():
        raise AppError('conflict','Время согласия на modeling context истекло.')
    scope=record['scope'];chat_id=scope['context']['identity']['chat_id']
    if session.gateway.modeling_recipient(chat_id)!=scope['recipient']:
        raise AppError('conflict','Чат или получатель изменился; требуется новое согласие.')


@contextmanager
def approved_turn(session,modeling,chat_id):
    if modeling is None:
        yield
        return
    manual(session)
    if (not isinstance(modeling,dict) or set(modeling)!={'ticket_id'} or
            not isinstance(modeling['ticket_id'],str)):
        raise AppError('denied','Нужен существующий server-owned modeling ticket.')
    record=session.modeling_context_ticket
    if not record or not record['approved'] or record['scope']['ticket_id']!=modeling['ticket_id']:
        raise AppError('denied','Нет отдельного согласия на modeling context.')
    if record['scope']['context']['identity']['chat_id']!=chat_id:
        raise AppError('denied','Согласие принадлежит другому чату.')
    validate(session,record)
    session.modeling_context_ticket=None  # Consume once before any provider IO.
    with session.modeling_ai_authority.approve(record['scope'],cancelled=session.turns.cancelled):
        yield
