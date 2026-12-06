"""Chat-bound committed facts for task progression or a legacy final summary."""
import secrets
import time
from flask import jsonify, request


def proposal_facts(action):
    if action['action']=='rename_symbol':
        return {key:action[key] for key in ('old_name','new_name')}
    # Only echo paths the model already named; side effects and warning text stay local.
    if action['action']=='project_command':
        command=action['command']
        operations=command.get('operations', [command]) if command['type']=='atomic_files' else [command]
    else:
        operations=action.get('operations',action.get('steps',[])) if action['action'] in ('transaction','plan') else [action]
    paths=[op.get(key) for op in operations for key in ('path','dest','old_path','new_path','scene','resource')]
    if action['action']=='edit_project_settings':paths.append('res://project.godot')
    return dict(operation=action['action'],paths=[p for p in paths if isinstance(p,str) and len(p)<=256])


def offer(session, plan, result, paths):
    session.report_ticket = None
    owner = session.pending_chat
    if result['state'] != 'COMMITTED':
        session.clear_task()
        return {}
    if not owner:
        session.clear_task()
        return {}
    offered={}
    names=plan.get('proposal_facts') or (plan['report_target'][1] if plan.get('report_target') else {})
    files=[d['path'] for d in plan['diffs'] if d['path'] in paths]
    facts=dict(names,state='COMMITTED',changed_files=len(files),warnings=len(plan.get('warnings',[])))
    if 'paths' in facts:facts['paths']=[p for p in files if p in facts['paths']][:30]
    if session.task_text and session.task_chat in (None,owner):
        if session.task_chat is None:
            session.task_chat=owner
        session.task_steps+=1
        session.task_receipts.append(facts)
        session.package_plan_id=result['plan_id'] if plan.get('batch') else None
        if plan.get('batch') or session.task_steps<8:
            ticket=dict(id=secrets.token_urlsafe(24),chat_id=owner,entry_id=result['entry_id'])
            session.continuation_ticket=(ticket,time.monotonic()+600)
            offered['continuation_request']=ticket
        else:
            session.clear_task()
            offered['continuation_limit']=True
        # An active task continues through assistant_turn instead of running a
        # competing summary-only report request for the same committed step.
        return offered
    if session.task_text:
        session.clear_task()
    if plan.get('report_target'):
        url, _ = plan['report_target']
        report_ticket=dict(chat_id=owner, entry_id=result['entry_id'])
        if 'paths' in facts:facts['paths']=facts['paths'][:12]
        session.report_ticket = (report_ticket, url, facts)
        offered.update(report_request=report_ticket,
                       **({'rename_report_request':report_ticket} if 'old_name' in facts else {}))
    return offered


def register(bp, session):
    @bp.post('/chat/rename/report')
    @bp.post('/chat/report')
    def report():
        body = request.get_json()
        key = body.get('turn_id')
        if key is not None and not session.turns.valid(key):
            return jsonify(error='Invalid turn_id'), 400
        with session.lock:
            issued = session.report_ticket
            if not issued or any(body.get(k) != v for k, v in issued[0].items()):
                return jsonify(error='Нет подтверждённого результата для этого чата'), 409
            ticket, url, facts = issued
            session.report_ticket = None
            if (session.last_receipt or {}).get('entry_id') != ticket['entry_id'] or session.pending:
                return jsonify(error='Состояние проекта уже изменилось'), 409
            cid = ticket['chat_id']
            turn = session.turn_context.set((cid, None))
            token = session.turns.begin(key)
            session.start_turn(False)
            session.clock.data['kind'] = 'write_report'
            answer = None
            try:
                if not session.turns.cancelled():
                    answer = session.write_report(cid, url, facts)
            except Exception:
                session.report_summary('provider_error')  # A fixed label, never exception text.
            finally:
                if session.turns.finish(token):
                    answer = None
                    session.report_summary('cancelled')
                summary_result = session.clock.data.get('summary_result') if session.clock else None
                session.finish_turn('final' if answer and summary_result == 'ok' else 'error')
                session.turn_context.reset(turn)
            if answer:
                return jsonify(ok=True, answer=session.present_answer(cid,answer), **session.remember(cid, [('agent', answer)]))
            note = 'Изменения применены. Итоговый ответ модели не получен; список файлов указан в результате операции.'
            return jsonify(ok=True, report_warning=note, **session.remember(cid, [('system', note)]))
