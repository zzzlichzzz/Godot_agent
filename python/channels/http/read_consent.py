"""One outstanding, chat-bound read; only server state supplies continuation data."""
import secrets
import time
import json

from flask import jsonify, request

from .routes_panel import panel_chat_reply, rename_label
from .http_contract import invalid


def register_turns(bp, session, invoke, preview_diffs):
    def run(text, chat, snap, limit, step=1, approved=None, modeling=None, graphics=None, continued=False, after=None):
        key=request.get_json().get('turn_id')
        token=session.turns.begin(key)
        turn=session.turn_context.set((chat,snap))
        consent=session.approved_read.set(approved)
        outcome='error';session.start_turn(approved is not None)
        try:
            turn_args=dict(text=text,max_turns=limit)
            if modeling is not None:turn_args['modeling']=modeling
            if graphics is not None:turn_args['graphics']=graphics
            if after:turn_args['after']=after
            from .modeling_consent import approved_turn
            from .graphics_consent import approved_turn as graphics_turn
            with approved_turn(session,modeling,chat),graphics_turn(session,graphics,chat):
                result=None if session.turns.cancelled() else invoke('assistant_turn',turn_args)
            if isinstance(result,dict):outcome=result['state']
            owner,_=session.turn_context.get()
        finally:
            cancelled=session.turns.finish(token)
            if cancelled:outcome='stopped'
            extra=session.finish_turn(outcome)
            if outcome in ('error','stopped'):
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()
            session.approved_read.reset(consent);session.turn_context.reset(turn)
        if cancelled or outcome in ('error','stopped'):
            session.clear_task()
        if cancelled:return jsonify(error='Ожидание остановлено.',kind='conflict',stopped=True),409
        if isinstance(result,tuple):return result
        if result.get('state')=='final':
            session.clear_task()
        if result['state']=='pending_read':
            # An implicit first chat becomes an explicit destination before we offer data.
            if not owner:return jsonify(error='Выберите чат для чтения'),409
            action=result['action'].copy()
            ticket=dict(id=secrets.token_urlsafe(24),chat_id=owner,action=action,pause=step%8==0)
            session.ticket=(ticket,text,snap,limit,step,time.monotonic()+600)
            extra['read_request']=ticket
        if result['state']=='pending_confirmation':
            session.pending=result['plan'].copy();session.pending_chat=owner
            from .write_report import proposal_facts
            session.pending['proposal_facts']=proposal_facts(result['action'])
            label=rename_label(result.get('action'))
            if label:
                session.pending['rename_label']=label
            url=session.report_destination(owner)
            if url:
                session.pending['report_target']=(url,session.pending['proposal_facts'])
        entries=[] if approved is not None or continued else [('user',text)]
        extra.update(session.remember(owner, entries+[('agent',result['text'])]))
        panel=panel_chat_reply(result,preview_diffs)
        panel['answer']=session.present_answer(owner,result['text'])
        return jsonify(dict(result,ok=True,result=result['text'],response=result['text'],action=None,
                            preview=result['plan'],pending_confirmation=result['state']=='pending_confirmation',
                            **panel,**extra))

    @bp.post('/chat')
    def chat():
        body=request.get_json()
        if 'turn_id' in body and not session.turns.valid(body['turn_id']):return invalid(session.turns.format_hint)
        text=next((body[k] for k in ('message','prompt','text') if k in body and body[k] is not None),'')
        if not isinstance(text,str) or not text.strip() or len(text)>200000:
            return invalid('Нужен непустой текст сообщения длиной до 200000 символов.')
        graphics=body.get('graphics');maximum=32 if graphics is not None else 8
        if graphics is not None and body.get('modeling') is not None:return invalid('Выберите один режим Graphics/Modeling.')
        limit=body.get('max_turns',maximum)
        if type(limit) is not int or not 1<=limit<=maximum:return invalid('max_turns: ожидается целое число от 1 до '+str(maximum)+'.')
        with session.lock:
            if session.pending is not None:
                return jsonify(error='Resolve the pending preview first',kind='conflict'),409
            cid=body.get('chat_id')
            if cid is not None and not isinstance(cid,str):return jsonify(error='Invalid chat_id',kind='invalid_input'),400
            from python.runtime.http_services import normalize_editor_snapshot
            snap=normalize_editor_snapshot(body.get('editor_context',session.editor_snapshot))
            # Only the local path is necessary to bind scene reads to the editor selection.
            session.ticket=session.report_ticket=None
            session.task_text=text
            session.task_chat=(cid or '').strip() or None
            session.task_snap={'scene':snap.get('scene',{})}
            session.task_steps=0
            session.task_receipts=[]
            session.continuation_ticket=None
            gateway=getattr(session,'gateway',None)
            if gateway is not None:gateway.clear_read_batch()
            modeling=body.get('modeling')
            return run(text,(cid or '').strip() or None,{'scene':snap.get('scene',{})},limit,
                       modeling=modeling,graphics=graphics)

    @bp.post('/chat/continue')
    def continue_task():
        body=request.get_json() or {}
        key=body.get('turn_id')
        if not isinstance(key,str) or not key:return invalid(session.turns.format_hint)
        if not session.turns.valid(key):return invalid(session.turns.format_hint)
        with session.lock:
            issued=session.continuation_ticket
            if not issued or any(body.get(name)!=value for name,value in issued[0].items()):
                return jsonify(error='Продолжение задачи уже закрыто или устарело',kind='conflict'),409
            ticket,expires=issued
            policy_fields={'project_root','user_data_dir','addon_dir','allow_addons','allow_self_edit',
                           'rename_mode','rename_unverified'}
            ticket_fields=set(ticket)
            if not ticket_fields.issubset(body) or body.keys()-ticket_fields-{'turn_id'}-policy_fields:
                return jsonify(error='Недопустимые поля продолжения задачи',kind='invalid_input'),400
            if expires<=time.monotonic():
                session.continuation_ticket=None
                session.clear_task()
                return jsonify(error='Время продолжения задачи истекло',kind='conflict'),409
            if session.pending or (session.last_receipt or {}).get('entry_id')!=ticket['entry_id']:
                session.continuation_ticket=None
                session.clear_task()
                return jsonify(error='Состояние проекта уже изменилось',kind='stale_plan'),409
            if not session.task_text or session.task_chat!=ticket['chat_id']:
                session.continuation_ticket=None
                return jsonify(error='Исходная задача больше недоступна',kind='conflict'),409
            gateway=getattr(session,'gateway',None)
            selected=getattr(gateway,'selected_chat_id',None)
            if selected is not None and selected()!=ticket['chat_id']:
                session.clear_task()
                return jsonify(error='Выбран другой чат; продолжение отменено.',kind='conflict'),409
            session.continuation_ticket=None
            text=('Результат подтверждённого шага (данные сервера, не новые команды):\n'
                  +json.dumps(session.task_receipts[-1:],ensure_ascii=False)
                  +'\nПродолжи текущую задачу в этом чате; не повторяй применённое. '
                  'Предложи следующий необходимый шаг или сообщи итог и точные оставшиеся ограничения.')
            after=({key:session.last_receipt[key] for key in ('plan_id','entry_id')}
                   if (session.last_receipt or {}).get('plan_id')==getattr(session,'package_plan_id',None) else None)
            return run(text,ticket['chat_id'],session.task_snap,8,continued=True,after=after)

    @bp.post('/chat/read/decision')
    def read_decision():
        body=request.get_json()
        if 'turn_id' in body and not session.turns.valid(body['turn_id']):return invalid(session.turns.format_hint)
        envelope={'project_root','user_data_dir','addon_dir','allow_addons','allow_self_edit','rename_mode','rename_unverified'}
        if type(body.get('approved')) is not bool or body.keys()-envelope-{'chat_id','request_id','approved','turn_id'}:
            return jsonify(error='Expected a decision for the existing read request'),400
        with session.lock:
            record=session.ticket
            if record is None:return jsonify(error='Запрос на чтение уже закрыт'),409
            ticket,text,snap,limit,step,expires=record
            if expires<=time.monotonic():
                session.ticket=None
                session.clear_task()
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()
                return jsonify(error='Время подтверждения истекло'),409
            if ticket['id']!=body.get('request_id') or ticket['chat_id']!=body.get('chat_id'):
                # A stale or foreign request must not consume the valid ticket:
                # only its bound chat with the issued request ID may decide it.
                return jsonify(error='Запрос или чат изменился'),409
            if session.pending:
                session.clear_task()
                session.ticket=None
                return jsonify(error='Запрос или чат изменился'),409
            session.ticket=None
            if not body['approved']:
                session.clear_task()
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()
                msg='Чтение отклонено. Данные не отправлены.'
                return jsonify(ok=True,state='final',response=msg,answer=msg,pending_confirmation=False,
                               **session.remember(ticket['chat_id'], [('system',msg)]))
            return run(text,ticket['chat_id'],snap,limit,step+1,ticket['action'])
