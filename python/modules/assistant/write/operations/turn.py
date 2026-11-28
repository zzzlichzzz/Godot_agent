"""Native model actions become previews, never implicit confirmation."""
import json
from python.kernel.errors import AppError
from ...shared.prompts import system_prompt
from ...shared.read_actions import READ_ACTIONS, execute_read, read_requests, unwrap_read
from ...shared.read_outcomes import read_outcomes
from .prepare import call as prepare_call

WRITE={'create_file','patch_file','move_file','transaction','plan','project_command','rename_file','rename_symbol','rename_node',
       'reparent_node','delete_node','edit_scene','create_scene','edit_resource','edit_project_settings'}

def read_feedback(ctx,action,report=None):
    try:
        tools,feedback=execute_read(ctx,action,30000)
    except AppError as error:
        tools=[]
        feedback=json.dumps({'error':{'kind':error.kind,'message':error.message}},ensure_ascii=False)
    if report:
        tool=tools[0] if tools else READ_ACTIONS[action['action']][0];report(tool,read_outcomes(tool,feedback))
    return 'Результат чтения:\n'+feedback

def same_read(current, previous):
    try:
        return previous is not None and read_requests(current,30000)==read_requests(previous,30000)
    except AppError:
        return False  # Allow the model to correct invalid arguments after read_feedback.

def call(args,ctx):
    try:gateway=ctx.port('interactive_gateway')
    except AppError as error:
        if error.kind!='unavailable':raise
        gateway=ctx.port('chat_gateway')
    text=args['text'];parts=[];last_rejected=None
    consent=getattr(gateway,'approved_read',None)
    prompt=system_prompt(ctx,preview=True,on_demand=consent is not None)
    previous_read=consent.get() if consent is not None else None
    repeated_read=False;refused=None;asked_for_shape=False
    if previous_read is not None:
        text=read_feedback(ctx,previous_read,getattr(gateway,'report_read',None))
    for number in range(1,args.get('max_turns',8)+1):
        packet=gateway.send(text,system_text=prompt)
        if not isinstance(packet,dict) or len(str(packet.get('raw','')))>200000:
            raise AppError('invalid_input','ответ модели превышает контракт')
        if packet.get('finish_reason')=='error':
            raise AppError('unavailable',str(packet.get('text') or 'ошибка шлюза чата'))
        if packet.get('finish_reason') in ('length','interrupted') or packet.get('parse_error'):
            text='Ответ оборвался или не разобран. Повтори ответ полностью.';continue
        action=packet.get('action')
        kind=action.get('action') if isinstance(action,dict) else None
        if action is not None and (not isinstance(kind,str) or not kind.strip()):
            if asked_for_shape or number==args.get('max_turns',8):
                return dict(state='final',text='Модель не указала имя действия строкой. Это действие не выполнено.',action=None,plan=None,turns_used=number)
            parts=[];asked_for_shape=True
            text=('Укажи одно действие в agent_action: поле "action" должно содержать строку с именем, '
                  'аргументы — отдельные поля того же объекта. Для обычного ответа не добавляй блок действия.')
            continue
        raw=packet.get('raw') or packet.get('text') or ''
        if packet.get('literal_report') and not action and packet.get('done'):
            return dict(state='final',text=packet['text'],action=None,plan=None,turns_used=number)
        if kind in READ_ACTIONS:
            action=unwrap_read(action)
            if consent is not None and kind in ('list_scene','lint_scene') and not ('path' in action or 'scene' in action):
                path=gateway.active_scene_path()
                if not path:
                    return dict(state='final',text='Нет сохранённой активной сцены. Укажите путь res:// к сцене или сохраните её и повторите запрос.',action=None,plan=None,turns_used=number)
                action=dict(action,path=path)
            if same_read(action,previous_read):
                if repeated_read:
                    return dict(state='final',text='Модель повторно запросила те же данные. Чтение остановлено; изменений нет.',action=None,plan=None,turns_used=number)
                repeated_read=True
                text='Результат этого чтения уже отправлен. Используй его; если нужна следующая страница, укажи next_offset как offset.'
                continue
            if consent is not None:
                return dict(state='pending_read',text=packet.get('text',''),action=action,plan=None,turns_used=number)
            previous_read=action;repeated_read=False;text=read_feedback(ctx,action);continue
        if kind=='plan' and action.get('continues'):
            steps=action.get('steps')
            if not isinstance(steps,list) or len(parts)+len(steps)>100:
                raise AppError('invalid_input','слишком много частей плана')
            parts.extend(steps);text='Продолжи план; ни один шаг ещё не применён.';continue
        if parts:
            if kind!='plan': raise AppError('invalid_input','ожидалась заключительная часть плана')
            checked=ctx.call_tool('judge',{'full_text':raw})
            if checked.get('action')!=action:
                raise AppError('invalid_input','заключительная часть плана не совпадает с ответом')
            action=dict(action,steps=parts+(action.get('steps') or []))
            raw='```agent_action\n'+json.dumps(action,ensure_ascii=False)+'\n```'
        if kind in WRITE:
            if refused and action==refused[0]:
                return dict(state='final',text=refused[1],action=None,plan=None,turns_used=number)
            checked=ctx.call_tool('judge',{'full_text':raw})
            if not checked['acceptable'] or checked.get('action')!=action:
                if action==last_rejected: raise AppError('invalid_input','Повторено то же отклонённое действие. Изменений нет.')
                last_rejected=action
                text='Исправь действие по проверке:\n'+json.dumps(checked,ensure_ascii=False)[:12000];continue
            try:preview=prepare_call({'action':action},ctx)
            except AppError as error:
                if error.kind!='invalid_input' or not error.details.get('structural_action'):raise
                code=error.details['native_code']
                if getattr(gateway,'report_refusal',None):gateway.report_refusal(error.details['structural_action'],code)
                if not refused and number<args.get('max_turns',8) and code in ('invalid_parent','invalid_node_type','invalid_root_type',
                        'node_not_local','property_missing','property_type','type_mismatch','value_schema','unknown_operation'):
                    refused=(action,error.message)
                    parts=[]
                    text=error.message+' Исправь предложение или объясни отказ. Если нужна только проверка сцены, используй lint_scene.'
                    continue
                return dict(state='final',text=error.message,action=None,plan=None,turns_used=number)
            if preview['state']=='ALREADY_SATISFIED':
                return {'state':'final','text':packet.get('text',''),'action':None,'plan':None,'turns_used':number}
            return {'state':'pending_confirmation','text':packet.get('text',''),'action':action,'plan':preview,'turns_used':number}
        if kind and kind not in ('done','none'):
            raise AppError('denied','действие не даёт разрешения: '+str(kind))
        checked=ctx.call_tool('judge',{'full_text':raw})
        if checked['acceptable'] and packet.get('done'):
            return {'state':'final','text':packet.get('text',''),'action':None,'plan':None,'turns_used':number}
        text='Исправь ответ; заверши маркером DONE. '+json.dumps(checked,ensure_ascii=False)[:12000]
    if refused:return dict(state='final',text=refused[1],action=None,plan=None,turns_used=number)
    raise AppError('unavailable','исчерпан лимит шагов диалога')
