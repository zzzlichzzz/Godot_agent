"""HTTP adapter: all planning, confirmation and effects belong to Agent."""
from flask import Blueprint,jsonify,request
from .read_consent import register_turns
from .http_contract import status,invalid
from . import write_report
from .routes_panel import receipt as describe_receipt

def register_chat_routes(app,agent,session,preview_diffs):
    bp=Blueprint('rebuild_chat',__name__)
    def invoke(name,args):
        answer=agent.call(name,args)
        if not answer['ok']:
            return jsonify(dict(answer,error=answer.get('message','Request failed'))),status(answer)
        return answer['result']
    register_turns(bp,session,invoke,preview_diffs)
    from .modeling_consent import register
    register(bp,session,invoke)
    from .graphics_consent import register as register_graphics
    register_graphics(bp,session,invoke)
    write_report.register(bp,session)
    @bp.post('/chat/confirm')
    def confirm():
        body=request.get_json()
        with session.lock:
            plan=session.pending
            if plan is None:return jsonify(error='No pending action',kind='not_found'),400
            if 'chat_id' in body and session.pending_chat and body['chat_id']!=session.pending_chat:
                return jsonify(error='Preview chat changed',kind='stale_plan'),409
            args=dict(plan_id=body.get('plan_id',plan['plan_id']),digest=body.get('digest',plan['digest']),approved=body.get('approved'))
            if args['plan_id']!=plan['plan_id'] or args['digest']!=plan['digest']:
                return jsonify(error='Preview identity changed',kind='stale_plan'),409
            result=invoke('assistant_confirm',args)
            if isinstance(result,tuple):return result
            session.pending=None
            if result['state']=='COMMITTED':session.last_receipt=result
            text,paths=describe_receipt(plan,result)
            offered=write_report.offer(session,plan,result,paths)
            return jsonify(dict(result,ok=True,message=text,changed_paths=paths,**offered,**session.finish_preview_note(text),
                                plan_started=False,plan_finished=result['state']=='COMMITTED'))
    @bp.post('/chat/rollback')
    def rollback():
        body=request.get_json()
        with session.lock:
            receipt=session.last_receipt
            if receipt is None:return jsonify(error='No committed plan',kind='not_found'),400
            result=invoke('assistant_rollback',dict(plan_id=body.get('plan_id',receipt['plan_id']),entry_id=body.get('entry_id',receipt['entry_id'])))
            if isinstance(result,tuple):return result
            session.last_receipt=session.report_ticket=None;session.clear_task()
            return jsonify(dict(result,ok=True,message='Restored through the journal'))
    @bp.post('/chat/rollback/preview')
    def rollback_preview():
        receipt=session.last_receipt
        return jsonify(ok=receipt is not None,plan=receipt,error=None if receipt else 'No committed plan')

    @bp.post('/chat/plan/step')
    def plan_step():
        return jsonify(error='Plans are atomic: use explicit /chat/confirm',kind='conflict'),409
    @bp.post('/chat/plan/stop')
    def plan_stop():
        with session.lock:
            plan=session.pending
            if plan is None:
                receipt=session.last_receipt
                if receipt and receipt.get('plan_id')==getattr(session,'package_plan_id',None):
                    result=invoke('assistant_turn',dict(text='Остановить пакет',after=dict(
                        plan_id=receipt['plan_id'],entry_id=receipt['entry_id'],stop=True)))
                    if isinstance(result,tuple):return result
                session.clear_task()
                return jsonify(ok=True,message='No pending plan')
            result=invoke('assistant_confirm',dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=False))
            if isinstance(result,tuple):return result
            session.pending=None;session.clear_task()
            return jsonify(dict(result,ok=True,**session.finish_preview_note('Plan stopped')))
    @bp.post('/chat/plan/rollback_chain')
    def rollback_chain():return rollback()
    @bp.post('/chat/editor/sync')
    def editor_sync():
        from python.runtime.http_services import normalize_editor_snapshot
        snapshot=request.get_json().get('editor_snapshot',{})
        session.editor_snapshot=normalize_editor_snapshot(snapshot)
        return jsonify(ok=True)
    @bp.post('/chat/editor/dirty')
    def editor_dirty():return editor_sync()
    @bp.get('/chat/progress')
    def progress():return jsonify(ok=True,busy=session.busy,active=session.busy,pending_confirmation=session.pending is not None,**session.progress)
    @bp.post('/chat/stop')
    def stop():
        body=request.get_json()
        if 'turn_id' in body:
            key=body['turn_id']
            if not session.turns.valid(key):return invalid(session.turns.format_hint)
            return jsonify(ok=session.turns.stop(key))
        gateway=getattr(session,'gateway',None)
        stopped=gateway.stop() if hasattr(gateway,'stop') else False
        return jsonify(ok=bool(stopped),message='Stop requested' if stopped else 'No cancellable browser turn; API requests have bounded timeouts')
    @bp.post('/tools/call')
    def tools_call():
        body=request.get_json();name=body.get('name');args=body.get('args',{})
        if not isinstance(name,str) or not name.strip() or not isinstance(args,dict):
            return invalid('Expected a tool name and an arguments object (args).')
        answer=agent.call(name,args)
        return jsonify(answer),200 if answer['ok'] else status(answer)
    @bp.get('/tools/list')
    def tools_list():return jsonify(ok=True,tools=agent.tools())
    app.register_blueprint(bp)
