"""One outstanding, chat-bound read; only server state supplies continuation data."""
import secrets
import time

from flask import jsonify, request

from .routes_panel import panel_chat_reply, rename_label
from .http_contract import invalid


def register_turns(bp, session, invoke, preview_diffs):
    def run(text, chat, snap, limit, step=1, approved=None, modeling=None, graphics=None):
        key=request.get_json().get('turn_id')
        token=session.turns.begin(key)
        turn=session.turn_context.set((chat,snap))
        consent=session.approved_read.set(approved)
        outcome='error';session.start_turn(approved is not None)
        try:
            turn_args=dict(text=text,max_turns=limit)
            if modeling is not None:turn_args['modeling']=modeling
            if graphics is not None:turn_args['graphics']=graphics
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
        if cancelled:return jsonify(error='Ожидание остановлено.',kind='conflict',stopped=True),409
        if isinstance(result,tuple):return result
        if result['state']=='pending_read':
            # An implicit first chat becomes an explicit destination before we offer data.
            if not owner:return jsonify(error='Выберите чат для чтения'),409
            action=result['action'].copy()
            ticket=dict(id=secrets.token_urlsafe(24),chat_id=owner,action=action,pause=step%8==0)
            session.ticket=(ticket,text,snap,limit,step,time.monotonic()+600)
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
            gateway=getattr(session,'gateway',None)
            if gateway is not None:gateway.clear_read_batch()
            modeling=body.get('modeling')
            return run(text,(cid or '').strip() or None,{'scene':snap.get('scene',{})},limit,
                       modeling=modeling,graphics=graphics)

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
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()
                return jsonify(error='Время подтверждения истекло'),409
            if ticket['id']!=body.get('request_id') or ticket['chat_id']!=body.get('chat_id') or session.pending:
                return jsonify(error='Запрос или чат изменился'),409
            session.ticket=None
            if not body['approved']:
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()
                msg='Чтение отклонено. Данные не отправлены.'
                return jsonify(ok=True,state='final',response=msg,answer=msg,pending_confirmation=False,
                               **session.remember(ticket['chat_id'], [('system',msg)]))
            return run(text,ticket['chat_id'],snap,limit,step+1,ticket['action'])
