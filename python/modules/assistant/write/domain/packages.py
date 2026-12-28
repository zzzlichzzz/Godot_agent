"""Closed mixed-plan envelope; stage semantics still belong to native preparation."""
from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel
from python.kernel.schema import validate
from ...shared.file_proposals import CONTENT, TEXT
from .core import validate_action

FILES={'create_file','patch_file','move_file'}
STRUCTURAL={'create_scene','edit_scene','edit_resource','edit_project_settings'}
STRUCTURAL_LIMIT=20
SCENE_LIMIT=64
SCENE_BATCH_STAGES=30
SCENE_BATCH_LIMIT=SCENE_LIMIT*SCENE_BATCH_STAGES
STRING={'type':'string','minLength':1,'maxLength':500}
BOOL={'type':'boolean'}
VALUE={'type':'object','properties':{'type':{'enum':['Nil','bool','int','float','String','StringName','NodePath',
         'Vector2','Vector2i','Vector3','Vector3i','Color','ResourcePath']},'value':{}},
       'required':['type','value'],'additionalProperties':False}
SCENE_VALUE={**VALUE,'type':['null','object']}


def obj(fields,optional=None):
    return dict(type='object',properties={**fields,**(optional or {})},required=list(fields),additionalProperties=False)


SCENE={
    'add_node':obj(dict(parent=STRING,name=STRING,type=STRING)),
    'set_node_property':obj(dict(node=STRING,property=STRING,value=SCENE_VALUE)),
    'attach_script':obj(dict(node=STRING,script=STRING),dict(replace_existing=BOOL)),
    'connect_signal':obj(dict(source=STRING,signal=STRING,target=STRING,method=STRING)),
    'reparent_node':obj(dict(node=STRING,new_parent=STRING),dict(keep_global_transform=BOOL)),
}
SCENE_INSTANCE={'instantiate_scene':obj(dict(parent=STRING,name=STRING,source_scene=STRING))}
SETTINGS={
    'set_main_scene':obj(dict(scene=STRING)),
    'add_input_action':obj(dict(name=STRING),dict(deadzone={'type':'number','minimum':0,'maximum':1})),
    'add_input_event':obj(dict(action=STRING,event=obj(dict(type=STRING),dict(
        key=STRING,physical=BOOL,ctrl=BOOL,alt=BOOL,shift=BOOL,meta=BOOL,
        button={'type':'integer'},device={'type':'integer'},axis={'type':'integer'},axis_value={'type':'number'})))),
    'set_layer_name':obj(dict(layer=STRING,index={'type':'integer'},name={'type':'string','maxLength':120})),
    'set_display_settings':obj({},dict(viewport_width={'type':'integer'},viewport_height={'type':'integer'},
        window_mode=STRING,resizable=BOOL,stretch_mode=STRING,stretch_aspect=STRING)),
}
RESOURCE={'set_property':obj(dict(target={'type':'array','items':STRING,'maxItems':8},property=STRING,value=VALUE))}


def mixed(action):
    return (action.get('action')=='plan' and isinstance(action.get('steps'),list)
            and any(isinstance(s,dict) and s.get('action') not in FILES for s in action['steps']))


def checked(value,schema):
    if validate(value,schema):
        raise AppError('invalid_input','Смешанный пакет: проверь обязательные поля, типы и разрешённые операции.')


def project_path(value,policy):
    rel=normalize_rel(value[6:] if isinstance(value,str) and value.startswith('res://') else '')
    if not rel or ':' in rel or value!='res://'+rel:
        raise AppError('denied','Смешанный пакет: требуется канонический путь res:// внутри проекта.')
    if (policy.deny_reason(rel) or rel.casefold().split('/')[0] in ('.godot','.agent_history')
            or rel.casefold().split('/')[-1]=='plugin.cfg'):
        raise AppError('denied','Смешанный пакет: путь закрыт политикой доступа.')
    return value


def paths(value):
    """Only declared path slots, never arbitrary source/property strings."""
    result=set()
    if isinstance(value,list):
        for item in value:result.update(paths(item))
    elif isinstance(value,dict):
        for key,item in value.items():
            if key in ('path','dest','scene','resource','script','source_scene') and isinstance(item,str):result.add(item)
            elif key=='value' and value.get('type')=='ResourcePath' and isinstance(item,str):result.add(item)
            else:result.update(paths(item))
    return result


def file_step(item):
    kind=item.get('action') if isinstance(item,dict) else None
    if not isinstance(kind,str) or kind not in FILES:
        raise AppError('denied','В transaction допустимы только create_file, patch_file и move_file.')
    fields={'create_file':dict(content=CONTENT),'patch_file':dict(search=TEXT,replace=CONTENT),
            'move_file':dict(dest=STRING)}[kind]
    checked(item,obj(dict(action={'enum':[kind]},path=STRING,**fields),dict(summary=TEXT)))
    for path in [item['path']]+([item['dest']] if kind=='move_file' else []):
        if path.lower().endswith(('.tscn','.tres','.res','.scn')) or path.casefold()=='res://project.godot':
            raise AppError('denied','Смешанный пакет: сцены, ресурсы и настройки требуют структурного действия.')


def _scene_sequence(operations):
    """Reject references that become invalid after an earlier scene move.

    Native preparation performs the same class of check, but it must see the
    complete sequence before the sequence is cut into package stages.
    """
    moved=set();created=set()
    for operation in operations:
        op=operation.get('op') if isinstance(operation,dict) else None
        if not isinstance(op,str):continue
        for key in ('node','parent','source','target','new_parent'):
            value=operation.get(key)
            path=value.replace('\\','/') if isinstance(value,str) else None
            if path in moved:
                raise AppError('invalid_input',
                               f'Сценарий сцены использует старый путь {path!r} после reparent_node.',
                               hint='Исправьте порядок операций или используйте новый путь после reparent_node.')
        if op in ('add_node','instantiate_scene'):
            parent=operation.get('parent');name=operation.get('name')
            if isinstance(parent,str) and isinstance(name,str):
                parent=parent.replace('\\','/')
                path=name if parent=='.' else parent+'/'+name
                if path in created:
                    raise AppError('invalid_input',f'Узел сцены создаётся повторно: {path}.',
                                   hint='Оставьте одно создание узла или используйте разные имена.')
                created.add(path)
        if op=='reparent_node':
            node=operation.get('node')
            if isinstance(node,str):
                node=node.replace('\\','/')
                if node in moved:
                    raise AppError('invalid_input',f'Узел сцены перемещается повторно: {node}.',
                                   hint='Используйте путь узла после первого reparent_node.')
                moved.add(node)


def _scene_fields(kind,limit,allow_instance):
    fields=dict(action={'enum':[kind]},
                operations={'type':'array','minItems':0 if kind=='create_scene' else 1,'maxItems':limit},
                scene=STRING)
    if kind=='create_scene':fields['root']=obj(dict(name=STRING,type=STRING),dict(script=STRING))
    allowed=dict(SCENE)
    if allow_instance:allowed.update(SCENE_INSTANCE)
    return fields,allowed


def _scene_stages(action,policy,*,allow_instance):
    kind=action.get('action');operations=action.get('operations')
    if kind not in ('create_scene','edit_scene') or not isinstance(operations,list):
        return [action]
    if len(operations)>SCENE_BATCH_LIMIT:
        raise AppError('invalid_input',f'Шаг {kind}: {len(operations)} операций, максимум {SCENE_BATCH_LIMIT}.',
                       hint=(f'Разделите операции на несколько действий; один автоматически разбиваемый scene-план '
                             f'может содержать не более {SCENE_BATCH_LIMIT} операций.'))
    fields,allowed=_scene_fields(kind,SCENE_BATCH_LIMIT,allow_instance)
    checked(action,obj(fields,dict(summary=TEXT)))
    for operation in operations:
        op=operation.get('op') if isinstance(operation,dict) else None
        if not isinstance(op,str) or op not in allowed:
            raise AppError('denied','Сценарий сцены содержит неизвестную или неподдерживаемую операцию.',
                           hint='Допустимые операции: '+', '.join(allowed)+'.')
        checked(operation,dict(allowed[op],properties=dict(allowed[op]['properties'],op={'enum':[op]}),
                               required=allowed[op]['required']+['op']))
    if len(operations)<=SCENE_LIMIT:return [action]
    _scene_sequence(operations)
    result=[]
    for offset in range(0,len(operations),SCENE_LIMIT):
        stage=dict(action,operations=operations[offset:offset+SCENE_LIMIT])
        if offset:
            stage['action']='edit_scene'
            stage.pop('root',None)
        result.append(stage)
    return result


def stage_manifest(stages):
    """Expose the immutable, exact stage composition in every package preview."""
    return [dict(index=index+1,step=dict(stage)) for index,stage in enumerate(stages)]


def _finish(stages,policy):
    if len(stages)>SCENE_BATCH_STAGES:
        raise AppError('invalid_input',f'Смешанный пакет содержит более {SCENE_BATCH_STAGES} стадий.')
    from python.kernel.csharp_transfer import guard_csharp_action
    for stage in stages:guard_csharp_action(stage)
    for path in paths(stages):project_path(path,policy)
    return stages


def split(action,policy):
    if action.get('action') in ('create_scene','edit_scene'):
        operations=action.get('operations')
        if isinstance(operations,list) and len(operations)>SCENE_LIMIT:
            return _finish(_scene_stages(action,policy,allow_instance=True),policy)
        return None
    if not mixed(action):return None
    validate_action(action)
    checked(action,obj(dict(action={'enum':['plan']},steps={'type':'array','minItems':1,'maxItems':30}),
                       dict(description=TEXT,continues={'enum':[False]})))
    stages=[];text=[];count=0
    def flush():
        if text:stages.append(dict(action='transaction',operations=text.copy()));text.clear()
    for item in action['steps']:
        if not isinstance(item,dict):raise AppError('invalid_input','Смешанный пакет: шаг должен быть объектом.')
        kind=item.get('action');count+=len(item.get('operations',[])) if kind=='transaction' and isinstance(item.get('operations'),list) else 1
        if not isinstance(kind,str) or kind not in FILES|STRUCTURAL|{'transaction'}:
            raise AppError('denied','Смешанный пакет: чтения, вложенные планы и неизвестные действия запрещены.')
        if kind in FILES:
            file_step(item)
            text.append(item)
        elif kind=='transaction':
            checked(item,obj(dict(action={'enum':[kind]},operations={'type':'array','minItems':1,'maxItems':30}),dict(summary=TEXT)))
            for operation in item['operations']:file_step(operation)
            text.extend(item['operations'])
        else:
            flush()
            operations=item.get('operations')
            limit=SCENE_LIMIT if kind in ('create_scene','edit_scene') else STRUCTURAL_LIMIT
            if kind in ('create_scene','edit_scene'):
                scene_stages=_scene_stages(item,policy,allow_instance=False)
                if len(scene_stages)>1:
                    stages.extend(scene_stages)
                    continue
            fields=dict(action={'enum':[kind]},operations={'type':'array','minItems':0 if kind=='create_scene' else 1,'maxItems':limit})
            if kind in ('create_scene','edit_scene'):fields['scene']=STRING
            if kind=='create_scene':fields['root']=obj(dict(name=STRING,type=STRING),dict(script=STRING))
            if kind=='edit_resource':fields['resource']=STRING
            checked(item,obj(fields,dict(summary=TEXT)))
            allowed=SETTINGS if kind=='edit_project_settings' else RESOURCE if kind=='edit_resource' else SCENE
            for operation in item['operations']:
                op=operation.get('op') if isinstance(operation,dict) else None
                if not isinstance(op,str) or op not in allowed:
                    raise AppError('denied', 'Смешанный пакет: неизвестная или неподдерживаемая структурная операция.',
                                   hint='Допустимые операции для этого шага: ' + ', '.join(allowed) + '.')
                checked(operation,dict(allowed[op],properties=dict(allowed[op]['properties'],op={'enum':[op]}),
                                       required=allowed[op]['required']+['op']))
            stages.append(item)
    flush()
    if count>30:raise AppError('invalid_input','Смешанный пакет содержит более 30 действий.')
    return _finish(stages,policy)
