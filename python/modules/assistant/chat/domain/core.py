"""K1 pure bounded loop; IO and native semantics arrive only as callbacks."""
from python.kernel.errors import AppError
from ...shared.read_actions import READ_ACTIONS
from ...shared.read_outcomes import read_outcomes

MAX_TURNS = 8
MAX_TEXT = 80000
MAX_REPLY = 200000
REFUSE_ACTIONS = frozenset(('create_file', 'patch_file', 'move_file', 'copy_file',
    'rename_symbol', 'plan', 'write_apply', 'write_preview', 'rollback',
    'write_rollback', 'project_command', 'run_check', 'chat', 'edit_scene',
    'create_scene', 'edit_project_settings', 'edit_resource', 'transaction',
    'rename_file', 'rename_node', 'reparent_node', 'delete_node'))
REFUSAL = ('Режим read-only: я могу прочитать проект и объяснить изменения, '
           'но не буду выполнять запись, plan или команды.')


def _read_payload(action):
    if not isinstance(action, dict):
        return None, {}
    payload = action.get('arguments') if isinstance(action.get('arguments'), dict) else action
    return action.get('action'), payload


def _read_paths(action):
    kind, payload = _read_payload(action)
    if kind in ('read_file', 'read_function'):
        paths = payload.get('paths') or [payload.get('path')]
    elif kind in ('list_scene', 'lint_scene') and 'content' not in payload:
        paths = [payload.get('path') or payload.get('scene')]
    else:
        return []
    return list(dict.fromkeys(path for path in paths if isinstance(path, str)
                              and path.startswith('res://') and len(path) <= 2048))


def _read_succeeded(names, feedback):
    try:
        failures = {'error', 'budget', 'not_found', 'denied', 'invalid_input', 'unavailable'}
        return bool(names) and all(not (set(read_outcomes(name, feedback)) & failures) for name in names)
    except (TypeError, ValueError):
        return True  # Domain callbacks may return already-rendered test or client text.


def _continuation(text, read_history, feedback):
    sections = []
    if read_history:
        sections.append('Результаты предыдущих чтений:\n'+'\n'.join(read_history))
    if feedback:
        sections.append('Результат предыдущего хода:\n'+feedback)
    sections.extend(('Исходная задача:\n'+text, 'Продолжите исходную задачу.'))
    return '\n\n'.join(sections)


def _finish(text, checked_files, budget, *, incomplete=False):
    suffix = []
    if incomplete:
        suffix.append('Осталось: исходная задача не получила законченного ответа.')
    if checked_files:
        suffix.append('Проверены файлы: '+', '.join(checked_files)+'.')
    if not suffix:
        return text[:budget]
    footer = '\n'.join(suffix)
    room = max(0, budget-len(footer)-1)
    return (text[:room]+'\n'+footer)[:budget]


def run_turn(text, send, system_prompt, execute, judge, *, max_turns=MAX_TURNS,
             budget_chars=MAX_TEXT, trace=None):
    """Return final STRING. Only app.call may construct the public object."""
    trace = trace if trace is not None else {}
    trace.update(turns_used=0, actions_executed=[], judge_summary={}, checked_files=[])
    prompt, final = text, ''
    fixed_context = len('Исходная задача:\n'+text+'\n\nПродолжите исходную задачу.')
    feedback_left = max(0, min(budget_chars, MAX_TEXT-fixed_context-128))
    read_history, checked_files = [], []
    for turn in range(max_turns):
        response = send(prompt[:MAX_TEXT], system_text=system_prompt(), max_chars=MAX_REPLY)
        trace['turns_used'] = turn+1
        final = response.get('text') or ''
        action = response.get('action')
        name = action.get('action') if isinstance(action, dict) else None
        name = name if isinstance(name, str) else None
        refusal = name in REFUSE_ACTIONS
        empty_answer = (bool(response.get('done')) and action is None and not final.strip()
                        and response.get('finish_reason') not in ('error', 'interrupted', 'length')
                        and not response.get('parse_error'))
        judgment = (dict(score=0, acceptable=False) if empty_answer else
                    judge(REFUSAL+'\n===DONE===' if refusal else response.get('raw') or final))
        trace['judge_summary'] = {'score': judgment.get('score', 0),
                                  'acceptable': bool(judgment.get('acceptable', False))}
        if refusal:
            return _finish(REFUSAL, checked_files, budget_chars)
        if response.get('finish_reason') in ('error', 'interrupted', 'length'):
            feedback = 'Поток ответа не завершён; повторите полный ответ без частичных действий.'
        elif response.get('parse_error'):
            feedback = 'Ошибка agent_action: '+str(response['parse_error'])
        elif empty_answer:
            feedback = 'Модель вернула пустой ответ; повторите исходную задачу с законченным ответом.'
        elif name in READ_ACTIONS:
            try:
                names, feedback = execute(action, feedback_left)
                trace['actions_executed'].extend(names)
                if names and _read_succeeded(names, feedback):
                    for path in _read_paths(action):
                        if path not in checked_files:
                            checked_files.append(path)
                    trace['checked_files'] = list(checked_files)
            except AppError as error:
                feedback = 'Чтение недоступно: '+error.message
        elif action is not None:
            feedback = 'Неизвестное действие: '+str(name)
            final = feedback
        elif response.get('done') and judgment.get('acceptable'):
            return _finish(final, checked_files, budget_chars)
        else:
            feedback = 'Оценка judge: %s. Исправьте ответ и завершите ===DONE===.' % judgment.get('score', 0)
        feedback = str(feedback)[:feedback_left]
        feedback_left -= len(feedback)
        if not feedback_left:
            return _finish(final or 'Бюджет контекста исчерпан.', checked_files, budget_chars,
                           incomplete=not bool(final.strip()))
        if name in READ_ACTIONS:
            read_history.append(feedback)
            feedback = ''
        prompt = _continuation(text, read_history, feedback)
    return _finish(final+'\nЛимит ходов исчерпан.', checked_files, budget_chars, incomplete=True)
