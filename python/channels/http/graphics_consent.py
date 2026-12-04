"""One-shot pixel-context consent, separate from artwork-file permission and reads."""
from contextlib import contextmanager
from copy import deepcopy
import secrets
import time
from flask import jsonify,request
from python.kernel.errors import AppError


def manual(session):
    authority=getattr(session,'graphics_manual',None)
    if not authority: raise AppError('unavailable','Graphics unavailable.')
    if not authority.matches_project(request.headers.get('X-Graphics-Project')): raise AppError('denied','Foreign Graphics project.')
    return authority


def validate(session,record):
    if record['expires']<=time.monotonic(): raise AppError('conflict','Graphics consent expired.')
    scope=record['scope'];identity=scope['context']['identity']
    if session.gateway.graphics_recipient(identity['chat_id'])!=scope['recipient']: raise AppError('conflict','Graphics chat/recipient changed.')
    with manual(session).grant(): current=session.graphics_context_check(identity)
    if current!=scope['context']: raise AppError('stale_plan','Graphics artwork changed after preparation.')


def register(bp,session,invoke):
    session.graphics_context_check=lambda identity:invoke('graphics_workspace',dict(action='ai_context',identity=identity))
    @bp.post('/graphics/context/prepare',endpoint='graphics_context_prepare')
    def prepare():
        with session.lock:
            authority=manual(session);body=request.get_json()
            if not isinstance(body,dict) or set(body)!={'identity','expected_revision'}: raise AppError('invalid_input','Graphics identity/revision required.')
            if session.pending: raise AppError('conflict','Resolve the pending proposal first.')
            with authority.grant(): context=session.graphics_context_check(body['identity'])
            if isinstance(context,tuple): return context
            if type(body['expected_revision']) is not int or body['expected_revision']!=context['revision']: raise AppError('stale_plan','Graphics revision changed.')
            scope=dict(ticket_id=secrets.token_urlsafe(24),draft_id='draw_'+secrets.token_hex(12),context=context,
                recipient=session.gateway.graphics_recipient(body['identity']['chat_id']),transport='provider')
            session.graphics_context_ticket=dict(scope=scope,expires=time.monotonic()+600,approved=False)
            return jsonify(ok=True,ticket=deepcopy(scope),expires_in=600,pixels='addressed indexed RGBA text',images=False,
                disable='Отказать/остановить ход. Только один Graphics turn, не другие документы/файлы.')
    @bp.post('/graphics/context/decision',endpoint='graphics_context_decision')
    def decision():
        with session.lock:
            manual(session);body=request.get_json();record=session.graphics_context_ticket
            if not isinstance(body,dict) or set(body)!={'ticket_id','approved'} or type(body['approved']) is not bool: raise AppError('invalid_input','Explicit Graphics context decision required.')
            if not record or record['scope']['ticket_id']!=body['ticket_id']: raise AppError('conflict','Graphics ticket replaced/closed.')
            if not body['approved']:
                session.graphics_context_ticket=None;return jsonify(ok=True,state='REJECTED')
            validate(session,record);record['approved']=True
            return jsonify(ok=True,state='APPROVED',ticket_id=body['ticket_id'])


@contextmanager
def approved_turn(session,graphics,chat_id):
    if graphics is None:
        yield;return
    manual(session)
    if not isinstance(graphics,dict) or set(graphics)!={'ticket_id'}: raise AppError('denied','Server-owned Graphics ticket required.')
    record=session.graphics_context_ticket
    if not record or not record['approved'] or record['scope']['ticket_id']!=graphics['ticket_id']: raise AppError('denied','Separate pixel-context consent required.')
    if record['scope']['context']['identity']['chat_id']!=chat_id: raise AppError('denied','Graphics ticket belongs to another chat.')
    validate(session,record);session.graphics_context_ticket=None
    with session.graphics_ai_authority.approve(record['scope'],cancelled=session.turns.cancelled): yield
