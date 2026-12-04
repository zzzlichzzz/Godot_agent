"""One outstanding, chat-bound read; only server state supplies continuation data."""
import secrets
import time
import json

from flask import jsonify, request

from .routes_panel import panel_chat_reply, rename_label
from .http_contract import invalid


def register_turns(bp, session, invoke, preview_diffs):
    def continuation_text(task, clarify=False):
        instruction = ('The task may not be complete. Continue it, or explicitly finish it.' if clarify else
                       'Continue the original task from the conversation history; do not repeat confirmed steps.')
        if clarify:
            instruction += ' Your last response ended without another action or explicit completion. Do not silently treat it as complete.'
        history=json.dumps(task.get('completed', [])[-8:], ensure_ascii=False, separators=(',', ':'))
        suffix=('\n\nConfirmed steps (metadata only; no file contents): '+history+
                '\n'+instruction+
                '\nIf the whole task is complete, end with ===TASK_DONE=== immediately before ===DONE===. '
                'Otherwise request the next read or propose its write for a fresh preview and approval.')
        original=task.get('text','')
        return original[:max(0,200000-len(suffix))]+suffix

    def selected_chat_matches(chat_id):
        gateway=getattr(session,'gateway',None)
        if gateway is None:return True
        try:selected=gateway.selected_chat_id()
        except Exception:return False
        if selected!=chat_id:return False
        task=session.task
        expected=(task or {}).get('identity')
        if expected is not None:
            try:return gateway.selected_chat_identity()==expected
            except Exception:return False
        return True

    def invalidate_task():
        session.ticket=session.report_ticket=session.continuation_ticket=session.task=None
        gateway=getattr(session,'gateway',None)
        if gateway is not None:gateway.clear_read_batch()

    def run(text, chat, snap, limit, step=1, approved=None, modeling=None, continuation=False):
        task=session.task
        continuation=bool(continuation and task and task.get('active'))
        key=request.get_json().get('turn_id')
        token=session.turns.begin(key)
        turn=session.turn_context.set((chat,snap))
        consent=session.approved_read.set(approved)
        outcome='error';session.start_turn(approved is not None);result=None;owner=chat
        clarification_used=False
        try:
            turn_args=dict(text=text,max_turns=limit)
            if modeling is not None:turn_args['modeling']=modeling
            from .modeling_consent import approved_turn
            with approved_turn(session,modeling,chat):
                result=None if session.turns.cancelled() else invoke('assistant_turn',turn_args)
                if isinstance(result,dict) and result.get('state')=='final' and continuation and not result.get('task_done'):
                    clarification_used=True
                    turn_args['text']=continuation_text(task,clarify=True)
                    result=None if session.turns.cancelled() else invoke('assistant_turn',turn_args)
            if isinstance(result,dict):
                outcome=result['state']
            owner,_=session.turn_context.get()
            if isinstance(result,dict) and task:
                if result['state']=='pending_confirmation':
                    task['active']=True
                    if owner:task['chat_id']=owner
                    task['finish_after_commit']=bool(result.get('task_done'))
                    from .write_report import proposal_facts
                    task['last_facts']=proposal_facts(result.get('action') or {})
                elif result['state']=='pending_read':
                    task['active']=True
                    if owner and not task.get('chat_id'):task['chat_id']=owner
                    gateway=getattr(session,'gateway',None)
                    if gateway is not None:
                        try:task['identity']=gateway.selected_chat_identity()
                        except Exception:pass
                elif result['state']=='final':
                    if result.get('task_done'):
                        session.task=None
                    elif continuation and clarification_used:
                        prior='Ранее подтверждённые изменения сохранены. ' if task.get('completed') else ''
                        note=(prior+'Не удалось подтвердить завершение исходной задачи. '
                              'Отправьте новое сообщение, чтобы продолжить.')
                        result=dict(result,text=note)
                        session.task=None
                    elif not continuation:
                        session.task=None
            if task and session.task is task and owner:
                gateway=getattr(session,'gateway',None)
                if gateway is not None:
                    try:task['identity']=gateway.selected_chat_identity()
                    except Exception:pass
        finally:
            cancelled=session.turns.finish(token)
            if cancelled:outcome='stopped'
            if cancelled or outcome=='error':invalidate_task()
            extra=session.finish_turn(outcome)
            if outcome in ('error','stopped'):
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()
            session.approved_read.reset(consent);session.turn_context.reset(turn)
        if cancelled:return jsonify(error='Ожидание остановлено.',kind='conflict',stopped=True,
                                    continuation_stopped=continuation,
                                     **({'task_warning':'Ранее подтверждённые изменения сохранены.'}
                                        if continuation and task and task.get('completed') else {})),409
        if isinstance(result,tuple):
            if not continuation or not (task and task.get('completed')):return result
            response,status=result
            try:
                data=response.get_json(silent=True)
                if isinstance(data,dict):
                    data['task_warning']='Ранее подтверждённые изменения сохранены; последующий шаг не завершён.'
                    return jsonify(data),status
            except (AttributeError,TypeError,ValueError):pass
            return result
        if result['state']=='pending_read':
            # An implicit first chat becomes an explicit destination before we offer data.
            if not owner:return jsonify(error='Выберите чат для чтения'),409
            action=result['action'].copy()
            ticket=dict(id=secrets.token_urlsafe(24),chat_id=owner,action=action,pause=step%8==0)
            session.ticket=(ticket,text,snap,limit,step,modeling,time.monotonic()+600,continuation)
            extra['read_request']=ticket
        if result['state']=='pending_confirmation':
            session.pending=result['plan'].copy();session.pending_chat=owner
            label=rename_label(result.get('action'))
            if label:
                session.pending['rename_label']=label
            url=session.report_destination(owner)
            if url:
                from .write_report import proposal_facts
                session.pending['report_target']=(url,proposal_facts(result['action']))
        entries=[] if approved is not None else [('user',text)]
        extra.update(session.remember(owner, entries+[('agent',result['text'])]))
        panel=panel_chat_reply(result,preview_diffs)
        panel['answer']=session.present_answer(owner,result['text'])
        if continuation:extra['continuation']=True
        if result.get('task_done'):extra['task_completed']=True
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
        limit=body.get('max_turns',8)
        if type(limit) is not int or not 1<=limit<=8:return invalid('max_turns: ожидается целое число от 1 до 8.')
        with session.lock:
            if session.pending is not None:
                return jsonify(error='Resolve the pending preview first',kind='conflict'),409
            cid=body.get('chat_id')
            if cid is not None and not isinstance(cid,str):return jsonify(error='Invalid chat_id',kind='invalid_input'),400
            from python.runtime.http_services import normalize_editor_snapshot
            snap=normalize_editor_snapshot(body.get('editor_context',session.editor_snapshot))
            # Only the local path is necessary to bind scene reads to the editor selection.
            session.ticket=session.report_ticket=session.continuation_ticket=None
            session.task=None
            gateway=getattr(session,'gateway',None)
            if gateway is not None:gateway.clear_read_batch()
            modeling=body.get('modeling')
            session.task=dict(text=text,chat_id=(cid or '').strip() or None,snap={'scene':snap.get('scene',{})},
                              limit=limit,modeling=modeling,active=False,steps=0,completed=[],clarifications=0)
            return run(text,(cid or '').strip() or None,{'scene':snap.get('scene',{})},limit,
                       modeling=modeling)

    @bp.post('/chat/continue')
    def continue_task():
        body=request.get_json()
        if 'turn_id' in body and not session.turns.valid(body['turn_id']):return invalid(session.turns.format_hint)
        envelope={'project_root','user_data_dir','addon_dir','allow_addons','allow_self_edit','rename_mode','rename_unverified'}
        if body.keys()-envelope-{'id','chat_id','entry_id','turn_id'} or not all(
                isinstance(body.get(key),str) and body[key] for key in ('id','chat_id','entry_id')):
            return jsonify(error='Expected the existing continuation ticket'),400
        with session.lock:
            issued=session.continuation_ticket
            if issued is None:return jsonify(error='Запрос продолжения уже закрыт'),409
            ticket,expires=issued
            task=session.task
            if expires<=time.monotonic():
                invalidate_task()
                return jsonify(error='Время продолжения истекло',kind='conflict'),409
            gateway=getattr(session,'gateway',None)
            if any(body.get(key)!=value for key,value in ticket.items()):
                return jsonify(error='Запрос продолжения не совпадает с выданным',kind='conflict'),409
            if (task is None or
                    not task.get('active') or task.get('chat_id')!=ticket['chat_id'] or
                    task.get('last_entry_id')!=ticket['entry_id'] or session.pending or
                    (session.last_receipt or {}).get('entry_id')!=ticket['entry_id'] or
                    not selected_chat_matches(ticket['chat_id'])):
                invalidate_task()
                return jsonify(error='Запрос, чат или квитанция изменились',kind='conflict'),409
            session.continuation_ticket=None
            return run(continuation_text(task),ticket['chat_id'],task.get('snap',{}),task.get('limit',8),
                       modeling=task.get('modeling'),continuation=True)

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
            ticket,text,snap,limit,step,modeling,expires,continuation=record
            if expires<=time.monotonic():
                invalidate_task()
                return jsonify(error='Время подтверждения истекло'),409
            if ticket['id']!=body.get('request_id') or ticket['chat_id']!=body.get('chat_id') or session.pending:
                return jsonify(error='Запрос или чат изменился'),409
            if not selected_chat_matches(ticket['chat_id']):
                invalidate_task()
                return jsonify(error='Выбран другой чат',kind='conflict'),409
            session.ticket=None
            if not body['approved']:
                task=session.task
                invalidate_task()
                msg='Чтение отклонено. Данные не отправлены.'
                if task and task.get('active'):msg+=' Ранее подтверждённые изменения сохранены.'
                return jsonify(ok=True,state='final',response=msg,answer=msg,pending_confirmation=False,
                               **session.remember(ticket['chat_id'], [('system',msg)]))
            return run(text,ticket['chat_id'],snap,limit,step+1,ticket['action'],modeling,
                       continuation=continuation)
