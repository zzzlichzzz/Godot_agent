"""One final, chat-bound summary of a committed write. No project-file reads."""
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
    session.continuation_ticket = None
    owner = session.pending_chat
    task = session.task
    if not owner or result['state'] != 'COMMITTED':
        if task and owner and task.get('chat_id') == owner:
            session.task = None
        return {}
    files=[d['path'] for d in plan['diffs'] if d['path'] in paths]
    if task and task.get('active') and task.get('chat_id') == owner:
        task['steps'] += 1
        task['clarifications'] = 0
        task['last_entry_id'] = result['entry_id']
        facts=task.pop('last_facts', {})
        if 'paths' in facts:facts['paths']=[p for p in files if p in facts['paths']][:12]
        facts.update(state='COMMITTED', changed_files=len(files))
        task['completed'].append(facts)
        if task.pop('finish_after_commit', False):
            session.task = None
            return dict(task_completed=True)
        if task['steps'] >= 8:
            session.task = None
            return dict(continuation_limit=True)
        ticket = dict(id=secrets.token_urlsafe(24), chat_id=owner, entry_id=result['entry_id'])
        session.continuation_ticket = (ticket, time.monotonic()+600)
        return dict(continuation_request=ticket)
    target = plan.get('report_target')
    if not target:
        return {}
    url, names = target
    ticket = dict(chat_id=owner, entry_id=result['entry_id'])
    facts = dict(names, state='COMMITTED', changed_files=len(files), warnings=len(plan.get('warnings', [])))
    if 'paths' in facts:facts['paths']=[p for p in files if p in facts['paths']][:12]
    session.report_ticket = (ticket, url, facts)
    return dict(report_request=ticket, **({'rename_report_request':ticket} if 'old_name' in facts else {}))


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
                pass  # Provider/navigation failure after commit must not invite a write retry.
            finally:
                if session.turns.finish(token): answer = None
                session.finish_turn('final' if answer else 'error')
                session.turn_context.reset(turn)
            if answer:
                return jsonify(ok=True, answer=session.present_answer(cid,answer), **session.remember(cid, [('agent', answer)]))
            note = 'Изменения применены. Итоговый ответ модели не получен; список файлов указан в результате операции.'
            return jsonify(ok=True, report_warning=note, **session.remember(cid, [('system', note)]))
