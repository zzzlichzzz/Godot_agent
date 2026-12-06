"""Native model actions become previews, never implicit confirmation."""
import json
import secrets
from python.kernel.errors import AppError
from ...shared.file_proposals import file_issue
from ...shared.prompts import system_prompt
from ...shared.read_actions import READ_ACTIONS, execute_read, read_requests, unwrap_read
from ...shared.read_proposal import checked_read
from ...shared.read_spellings import canonical_read_name
from ...shared.read_outcomes import read_outcomes
from .prepare import call as prepare_call
from .proposal import Correction, judge_hint, model_error, plan_error, unknown_hint, validation_reason
from ..domain.packages import split as split_package
from .package import advance as advance_package, finished as package_finished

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

def prepared_read(ctx,gateway,action,consent):
    """Resolve the editor scene and validate one read before it becomes a ticket."""
    kind=action.get('action')
    try:action=unwrap_read(action)
    except AppError as error:return None,error.message
    if consent is not None and kind in ('list_scene','lint_scene') and not ('path' in action or 'scene' in action):
        path=gateway.active_scene_path()
        if not path:
            return None,'Нет сохранённой активной сцены. Укажите путь res:// к сцене или сохраните её и повторите запрос.'
        action=dict(action,path=path)
    if consent is not None:
        try:action=checked_read(ctx.registry,action)
        except AppError as error:return None,error.message
    return action,None

def read_batch(gateway):
    batch=getattr(gateway,'read_batch',None)
    if batch is None:return None
    current=getattr(gateway,'current_chat_id',lambda:None)()
    if batch.get('chat_id') not in (None,current):
        gateway.clear_read_batch();return None
    return batch

def queue_reads(gateway,actions,errors=()):
    queue=getattr(gateway,'queue_reads',None)
    if queue is not None:queue(actions,errors)

def unfinished(number):
    return dict(state='final',text='Не удалось получить однозначный законченный ответ модели. '
                'Действие не выполнено, файлы не изменены. Можно продолжить этот чат и попросить меньший законченный шаг.',
                action=None,plan=None,turns_used=number)

def call(args,ctx):
    if 'after' in args:return advance_package(args['after'],ctx)
    try:gateway=ctx.port('interactive_gateway')
    except AppError as error:
        if error.kind!='unavailable':raise
        gateway=ctx.port('chat_gateway')
    if args.get('graphics') is not None:
        if args.get('modeling') is not None: raise AppError('denied','Choose one artwork mode per turn.')
        from .graphics import run
        return run(args,ctx,gateway)
    if args.get('max_turns',8)>8: raise AppError('invalid_input','Only staged Graphics permits more than eight rounds.')
    if args.get('modeling') is not None:
        from .modeling import run
        return run(args,ctx,gateway)
    text=args['text'];parts=[];repair=Correction(args.get('max_turns',8))
    consent=getattr(gateway,'approved_read',None)
    prompt=system_prompt(ctx,preview=True,on_demand=consent is not None)
    previous_read=consent.get() if consent is not None else None
    repeated_read=False;refused=None;asked_for_shape=False;pending_read_intent=None
    pending_read_queue=[];pending_read_errors=[];unframed_asked=0
    batch=read_batch(gateway)
    if previous_read is not None:
        feedback=read_feedback(ctx,previous_read,getattr(gateway,'report_read',None))
        if batch is not None:
            batch['feedback'].append(feedback)
            while batch.get('remaining'):
                queued=batch['remaining'].pop(0)
                prepared,error=prepared_read(ctx,gateway,queued,consent)
                if error:
                    batch['errors'].append(error);continue
                if same_read(prepared,previous_read):
                    batch['errors'].append('Повторное чтение пропущено.');continue
                return dict(state='pending_read',text='',action=prepared,plan=None,turns_used=1)
            feedback='\n'.join([*batch['feedback'],*('Ошибка чтения: '+error for error in batch.get('errors',[]))])
            gateway.clear_read_batch();batch=None
        text=feedback
    noop_seen=False
    for number in range(1,args.get('max_turns',8)+1):
        packet=gateway.send(text,system_text=prompt)
        if not isinstance(packet,dict) or any(not isinstance(packet.get(k,''),str) or len(packet.get(k,''))>200000 for k in ('raw','text')):
            raise model_error('Ответ модели не соответствует формату или превышает лимит.')
        if packet.get('finish_reason')=='error':
            raise AppError('unavailable',str(packet.get('text') or 'ошибка шлюза чата'))
        if packet.get('finish_reason')=='interrupted':raise AppError('unavailable','Связь прервалась. Проверьте чат перед повторной отправкой.')
        if packet.get('finish_reason')=='length' or packet.get('parse_error'):
            reason=('Ответ обрезан: сократи сообщение и предложи меньший законченный шаг.' if packet.get('finish_reason')=='length'
                    else 'Получено рассуждение без итогового ответа. Пришли итоговый ответ.' if packet['parse_error']=='thinking_without_answer'
                    else 'Границы команды потеряны при отображении.' if packet['parse_error']=='lost_proposal_boundary'
                    else 'Не удалось разобрать JSON или его границы.')
            if repair.requested or number>=repair.limit:
                return unfinished(number)
            parts=[];text=repair.request(number,reason+' Если предлагаешь действие, помести один JSON в отдельный конечный блок: строка ```agent_action, JSON, строка ```, затем ===DONE===.');continue
        candidates=packet.get('unframed_candidates')
        if not isinstance(candidates,list):
            candidate=packet.get('unframed_candidate')
            candidates=[candidate] if isinstance(candidate,dict) else []
        if pending_read_intent is not None:
            marker,original=pending_read_intent;pending_read_intent=None
            if (packet.get('done') and packet.get('action') is None and packet.get('text')==marker
                    and packet['raw'].strip() in (marker,marker+'\n===DONE===')):
                prepared=[];errors=[]
                for item in original:
                    value,error=prepared_read(ctx,gateway,item,consent)
                    if error:errors.append(error)
                    else:prepared.append(value)
                if not prepared:
                    text=repair.ask(number,'Не удалось проверить чтения: '+' '.join(errors)
                                    +' Пришли одно исправленное чтение отдельным блоком agent_action.')
                    continue
                packet=dict(packet,action=prepared[0],text='',literal_report=False)
                pending_read_queue=prepared[1:];pending_read_errors=errors
        if (consent is not None and not parts and candidates and packet.get('action') is None
                and all(isinstance(item,dict) and isinstance(item.get('action'),str)
                        and item['action'] in READ_ACTIONS for item in candidates)):
            if unframed_asked>=2:
                return dict(state='final',text='Не удалось подтвердить, что JSON был запросом чтения. Данные не отправлены.',action=None,plan=None,turns_used=number)
            unframed_asked+=1
            text=repair.ask(number,'JSON без метки agent_action неоднозначен: чтение ещё не запрошено.')
            marker='AGENT_READ '+secrets.token_hex(8)
            pending_read_intent=(marker,candidates)
            names=', '.join(item['action'] for item in candidates)
            text+=('\nЕсли предыдущие JSON были запросами чтения ('+names+'), ответь только следующей строкой без оформления:\n'
                   +marker+'\nЕсли это был пример, ответь на вопрос обычным текстом.')
            continue
        action=packet.get('action')
        kind=action.get('action') if isinstance(action,dict) else None
        spelling_note=''
        if (consent is not None and isinstance(kind,str) and kind not in READ_ACTIONS
                and kind not in WRITE and not ctx.registry.get(kind)):
            canonical=canonical_read_name(kind)
            if canonical:
                spelling_note=f'Распознано имя чтения: {kind} → {canonical}.'
                action=dict(action,action=canonical);kind=canonical
        if action is not None and (not isinstance(kind,str) or not kind.strip()):
            if asked_for_shape or number==args.get('max_turns',8):
                return dict(state='final',text='Модель не указала имя действия строкой. Это действие не выполнено.',action=None,plan=None,turns_used=number)
            parts=[];asked_for_shape=True
            text=('Укажи одно действие в agent_action: поле "action" должно содержать строку с именем, '
                  'аргументы — отдельные поля того же объекта. Для обычного ответа не добавляй блок действия.')
            continue
        raw=packet.get('raw') or packet.get('text') or ''
        problem=plan_error(action,parts) or file_issue(action)
        if problem:
            parts=[];text=repair.request(number,problem);continue
        if packet.get('literal_report') and not action and packet.get('done'):
            return dict(state='final',text=packet['text'],action=None,plan=None,turns_used=number)
        if kind in READ_ACTIONS:
            try:action=unwrap_read(action)
            except AppError as error:
                text=repair.request(number,error.message);continue
            if consent is not None and kind in ('list_scene','lint_scene') and not ('path' in action or 'scene' in action):
                path=gateway.active_scene_path()
                if not path:
                    return dict(state='final',text='Нет сохранённой активной сцены. Укажите путь res:// к сцене или сохраните её и повторите запрос.',action=None,plan=None,turns_used=number)
                action=dict(action,path=path)
            if consent is not None:
                try:action=checked_read(ctx.registry,action)
                except AppError as error:
                    if error.kind!='invalid_input':raise
                    text=repair.request(number,error.message);continue
            if same_read(action,previous_read):
                if repeated_read:
                    return dict(state='final',text='Модель повторно запросила те же данные. Чтение остановлено; изменений нет.',action=None,plan=None,turns_used=number)
                repeated_read=True
                text='Результат этого чтения уже отправлен. Используй его; если нужна следующая страница, укажи next_offset как offset.'
                continue
            if consent is not None:
                if pending_read_queue or pending_read_errors:
                    queue_reads(gateway,pending_read_queue,pending_read_errors)
                return dict(state='pending_read',text='\n'.join(filter(None,(packet.get('text',''),spelling_note))),
                            action=action,plan=None,turns_used=number)
            previous_read=action;repeated_read=False;text=read_feedback(ctx,action);continue
        if kind=='plan' and action.get('continues'):
            parts.extend(action['steps']);text='Продолжи план; ни один шаг ещё не применён.';continue
        if parts:
            checked=ctx.call_tool('judge',{'full_text':raw})
            if checked.get('action')!=action:
                parts=[];text=repair.request(number,'Заключительная часть плана не совпадает с ответом.');continue
            action=dict(action,steps=parts+(action.get('steps') or []))
            parts=[]
            raw='```agent_action\n'+json.dumps(action,ensure_ascii=False)+'\n```'
        if kind in WRITE:
            if refused and action==refused[0]:
                return dict(state='final',text=refused[1],action=None,plan=None,turns_used=number)
            try:stages=split_package(action,ctx.path_policy)
            except AppError as error:
                if error.kind!='invalid_input':raise
                text=repair.request(number,'Смешанный пакет: проверь формат шагов и документированные операции.');continue
            checked=ctx.call_tool('judge',{'full_text':raw})
            # The legacy judge does not model staged dependencies. It still proves
            # exact frame/action identity; the module validates the whole envelope
            # and judges/prepares every actual stage separately, before its preview.
            if (not checked['acceptable'] and stages is None) or checked.get('action')!=action:
                text=repair.request(number,judge_hint(checked,action));continue
            try:preview=prepare_call({'action':action},ctx)
            except AppError as error:
                if error.kind!='invalid_input':raise
                if not error.details.get('structural_action'):
                    text=repair.request(number,validation_reason(error.message) or 'Не удалось подготовить действие: проверь обязательные поля и их типы.');continue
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
                if preview.get('batch'):return package_finished()
                if noop_seen or number>=args.get('max_turns',8):
                    return dict(state='final',text='Задача не завершена: предложение не меняет текущие файлы, '
                                'а следующий необходимый шаг модель не предложила. Новых изменений нет; '
                                'ранее подтверждённые изменения сохранены.',action=None,plan=None,turns_used=number)
                noop_seen=True
                text=('Предложенное изменение уже соответствует текущим байтам; '
                      'новой записи не было. Это не подтверждение завершения всей задачи. '
                      'Предложи следующий недостающий шаг, не повторяя это действие, '
                      'либо дай точный итог, если все результаты действительно выполнены.')
                continue
            return {'state':'pending_confirmation','text':packet.get('text',''),'action':action,'plan':preview,'turns_used':number}
        if kind and kind not in ('done','none'):
            if consent is None or kind=='command' or ctx.registry.get(kind):
                raise AppError('denied','Модель не может вызывать эту операцию напрямую.')
            text=repair.request(number,unknown_hint(kind,WRITE|READ_ACTIONS.keys()));continue
        checked=ctx.call_tool('judge',{'full_text':raw})
        if checked['acceptable'] and packet.get('done'):
            return {'state':'final','text':packet.get('text',''),'action':None,'plan':None,'turns_used':number}
        text='Исправь ответ; заверши маркером DONE. '+json.dumps(checked,ensure_ascii=False)[:12000]
    if refused:return dict(state='final',text=refused[1],action=None,plan=None,turns_used=number)
    return unfinished(number)
