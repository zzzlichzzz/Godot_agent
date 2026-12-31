"""K1 fresh semantic tests: domain returns STRING; app alone wraps diagnostics."""
from importlib import import_module
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError

CORE = 'python.modules.assistant.chat.domain.core'

def reply(text='answer', action=None, done=True, finish='stop', error=''):
    return dict(text=text, raw=text+('\n===DONE===' if done else ''), action=action,
                done=done, finish_reason=finish, parse_error=error)

class Scripted:
    def __init__(self, values):
        self.values=iter(values); self.prompts=[]; self.systems=[]
    def system_prompt(self, **kwargs): return 'native-system'
    def send(self, prompt, **kwargs):
        self.prompts.append(prompt); self.systems.append(kwargs.get('system_text'))
        return next(self.values)

def run(values, *, turns=8, budget=80000, scores=None):
    port=Scripted(values); trace={}; executed=[]; judged=[]
    judgments=iter(scores or [dict(score=74,acceptable=True)]*8)
    def judge(raw): judged.append(raw); return next(judgments)
    def execute(action,limit):
        executed.append((action,limit)); return (['read'], 'read-content')
    result=import_module(CORE).run_turn('user-text',port.send,port.system_prompt,
        execute,judge,max_turns=turns,budget_chars=budget,trace=trace)
    return result,trace,port,executed,judged

def test_final_is_string_and_done_uses_raw_response():
    result,trace,port,executed,judged=run([reply()])
    assert result=='answer' and isinstance(result,str)
    assert trace==dict(turns_used=1,actions_executed=[],judge_summary={'score':74,'acceptable':True},
                       checked_files=[])
    assert port.prompts==['user-text'] and executed==[] and judged==['answer\n===DONE===']

def test_read_action_even_with_done_runs_then_final_answer():
    action={'action':'read_file','paths':['res://a.gd']}
    result,trace,port,executed,judged=run([reply('read first',action),reply('final')])
    assert result=='final\nПроверены файлы: res://a.gd.'
    assert trace['turns_used']==2 and trace['actions_executed']==['read']
    assert len(executed)==1 and executed[0][0]==action and 0<executed[0][1]<80000
    assert 'read-content' in port.prompts[1]
    assert all(system=='native-system' for system in port.systems)
    assert len(judged)==2

def test_multiple_reads_keep_all_prior_results_and_report_checked_files():
    first={'action':'read_file','path':'res://one.gd'}
    second={'action':'read_file','path':'res://two.gd'}
    port=Scripted([reply('read one',first),reply('read two',second),reply('answer')])
    trace={}
    facts={first['path']:'FACT_ONE: first binding',second['path']:'FACT_TWO: second binding'}
    def execute(action, _limit):
        return ['read'],facts[action['path']]
    result=import_module(CORE).run_turn('Find the complete binding chain',port.send,
        port.system_prompt,execute,lambda _raw:dict(score=74,acceptable=True),trace=trace)
    assert 'Find the complete binding chain' in port.prompts[2]
    assert 'FACT_ONE: first binding' in port.prompts[2]
    assert 'FACT_TWO: second binding' in port.prompts[2]
    assert result.endswith('Проверены файлы: res://one.gd, res://two.gd.')
    assert trace.get('checked_files')==['res://one.gd','res://two.gd']


def test_failed_read_is_not_reported_as_checked():
    action={'action':'read_file','path':'res://private.gd'}
    port=Scripted([reply('read failed',action),reply('The file was unavailable.')])
    trace={}
    def execute(_action, _limit):
        return ['read'], '[{"error":{"kind":"denied","message":"not readable"}}]'
    result=import_module(CORE).run_turn('Explain the script',port.send,port.system_prompt,
        execute,lambda _raw:dict(score=74,acceptable=True),trace=trace)
    assert 'not readable' in port.prompts[1]
    assert 'Проверены файлы:' not in result
    assert trace.get('checked_files')==[]


def test_empty_done_answer_is_retried_instead_of_returned():
    result,trace,port,executed,judged=run([reply('',done=True),reply('recovered')])
    assert result=='recovered' and trace['turns_used']==2
    assert 'пуст' in port.prompts[1].lower()

def test_turn_limit_reports_unfinished_answer_and_checked_file():
    action={'action':'read_file','path':'res://one.gd'}
    result,trace,port,executed,judged=run([
        reply('reading',action),reply('still incomplete',done=False)],turns=2)
    assert 'Лимит ходов' in result
    assert 'не получила законченного ответа' in result.lower()
    assert 'Проверены файлы: res://one.gd.' in result

def test_cancelled_model_request_is_not_retried():
    calls=[]
    def send(prompt, **_kwargs):
        calls.append(prompt)
        raise AppError('unavailable','Ожидание остановлено.')
    with pytest.raises(AppError,match='Ожидание остановлено'):
        import_module(CORE).run_turn('user-text',send,lambda:'native-system',
            lambda *_args:pytest.fail('read should not run'),lambda _raw:pytest.fail('judge should not run'))
    assert calls==['user-text']

@pytest.mark.parametrize('name', ['create_file','patch_file','move_file','copy_file','rename_symbol',
                                  'plan','write_apply','rollback','project_command','run_check','chat'])
def test_write_plan_exec_and_recursive_requests_are_polite_refusals(name):
    result,trace,port,executed,judged=run([reply('request',{'action':name})])
    assert isinstance(result,str) and 'read-only' in result and executed==[]
    assert trace['actions_executed']==[] and trace['turns_used']==1

def test_low_native_judge_score_retries_despite_done():
    result,trace,port,executed,judged=run([reply('bad'),reply('correct')],
        scores=[dict(score=20,acceptable=False),dict(score=74,acceptable=True)])
    assert result=='correct' and trace['turns_used']==2
    assert '20' in port.prompts[1] and trace['judge_summary']=={'score':74,'acceptable':True}

def test_unknown_action_is_explained_and_bounded():
    result,trace,port,executed,judged=run([reply('unknown',{'action':'invented'})]*2,turns=2)
    assert trace['turns_used']==2 and not executed and 'Неизвестное действие' in result

@pytest.mark.parametrize('finish', ['error','interrupted'])
def test_error_and_incomplete_do_not_execute_partial_action(finish):
    result,trace,port,executed,judged=run([reply('partial',{'action':'read_file','paths':['res://a.gd']},False,finish),reply('recovered')])
    assert result=='recovered' and not executed and trace['turns_used']==2

def test_budget_truncates_output_and_tool_feedback():
    result,trace,port,executed,judged=run([reply('x'*40)],budget=7)
    assert len(result)<=7

def test_turn_budget_stops_missing_done():
    result,trace,port,executed,judged=run([reply('unfinished',done=False)]*2,turns=2)
    assert trace['turns_used']==2 and 'Лимит ходов' in result

def test_synthetic_multi_action_plan_never_expands_steps():
    result,trace,port,executed,judged=run([reply('multi',{'action':'plan','steps':[{'action':'read_file','paths':['res://a.gd']}]} )])
    assert 'read-only' in result and not executed

def test_registry_effect_is_checked_before_dispatch():
    calls=[]
    ctx=SimpleNamespace(registry=SimpleNamespace(get=lambda name:SimpleNamespace(spec=SimpleNamespace(effects='write'))),
                        call_tool=lambda *args:calls.append(args))
    with pytest.raises(AppError) as caught:
        import_module('python.modules.assistant.chat.app').execute_read(ctx,{'action':'read_file','paths':['res://a.gd']},80000)
    assert caught.value.kind=='denied' and calls==[]
