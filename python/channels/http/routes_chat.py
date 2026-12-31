"""HTTP adapter: all planning, confirmation and effects belong to Agent."""
import re
from flask import Blueprint,jsonify,request
from .read_consent import register_turns
from .http_contract import status,invalid
from . import write_report
from .routes_panel import receipt as describe_receipt

def register_chat_routes(app,agent,session,preview_diffs,rollback_preview_info):
    bp=Blueprint('rebuild_chat',__name__)
    def invoke(name,args):
        answer=agent.call(name,args)
        if not answer['ok']:
            if name == 'assistant_turn' and session.clock:
                session.clock.failed(answer['kind'], answer.get('details', {}))
            return jsonify(dict(answer,error=answer.get('message','Request failed'))),status(answer)
        return answer['result']
    register_turns(bp,session,invoke,preview_diffs)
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
            receipt_id=result.get('entry_id','') if result['state']=='COMMITTED' else ''
            return jsonify(dict(result,ok=True,message=text,changed_paths=paths,**offered,**session.finish_preview_note(text,receipt_id),
                                plan_started=False,plan_finished=result['state']=='COMMITTED'))
    @bp.post('/chat/rollback')
    def rollback():
        body=request.get_json(silent=True)
        if body is None:body={}
        if not isinstance(body,dict):return invalid('Expected a JSON object.')
        requested=body.get('entry_id')
        with session.lock:
            receipt=session.last_receipt
            if requested in (None,''):
                if receipt is None:return jsonify(error='No committed plan',kind='not_found'),400
                entry_id=receipt.get('entry_id','');plan_id=receipt.get('plan_id','')
            else:
                if not isinstance(requested,str) or requested.count('#')!=1:
                    return invalid('Expected an entry_id in <plan_id>#<n> form.')
                plan_id,_,ordinal=requested.partition('#')
                if (re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',plan_id) is None
                        or re.fullmatch(r'[0-9]{1,10}',ordinal) is None or int(ordinal)<1):
                    return invalid('Expected an entry_id in <plan_id>#<n> form.')
                entry_id=requested
            if not entry_id or not plan_id:return invalid('Rollback receipt is incomplete.')
            result=invoke('assistant_rollback',dict(plan_id=plan_id,entry_id=entry_id))
            if isinstance(result,tuple):return result
            detail=result.get('result',{}) if isinstance(result,dict) else {}
            paths=[]
            if isinstance(detail,dict):
                for row in detail.get('restored',[]):
                    if isinstance(row,dict) and isinstance(row.get('path'),str):paths.append(row['path'])
                for path in detail.get('removed',[]):
                    if isinstance(path,str):paths.append(path)
            paths=list(dict.fromkeys(paths))
            session.last_receipt=session.report_ticket=None;session.clear_task()
            return jsonify(dict(result,ok=True,message='Restored through the journal',paths=paths))
    @bp.post('/chat/rollback/preview')
    def rollback_preview():
        body=request.get_json(silent=True)
        if body is None:body={}
        if not isinstance(body,dict):return invalid('Expected a JSON object.')
        entry_id=body.get('entry_id','')
        if entry_id is None:entry_id=''
        if not isinstance(entry_id,str):return invalid('entry_id must be a string.')
        with session.lock:
            if not entry_id:
                receipt=session.last_receipt
                entry_id=receipt.get('entry_id','') if isinstance(receipt,dict) else ''
            if not entry_id:
                return jsonify(found=False,blocked=False,gone=False,description='')
            info=rollback_preview_info(entry_id)
            if info is None:
                return jsonify(found=False,blocked=False,gone=True,description='',entry_id=entry_id)
            blockers=info.get('newer_same_file') or []
            blocked=bool(info.get('blocked') or blockers)
            path=info.get('path') or (info.get('paths') or [''])[0]
            if blocked:
                description='Нельзя безопасно откатить эту запись: состояние файла отличается от квитанции или его не удалось проверить. Сначала проверьте текущие правки.'
            else:
                description='Откатить изменение %s?' % path if path else 'Откатить это изменение?'
            return jsonify(found=True,blocked=blocked,gone=False,description=description,
                           entry_id=info.get('id') or entry_id,chain_id=info.get('chain_id',''),
                           chain_total=info.get('chain_total',0))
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
    def rollback_chain():
        return jsonify(ok=False,kind='conflict',error=(
            'Откат всех стадий пакета пока недоступен; файлы не изменены. '
            'Откатывайте подтверждённые стадии по отдельности, от новой к старой.')),409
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
