"""Bounded, non-authoritative intent contract for AI-authored 3D assets."""
import math
import re
from copy import deepcopy
from python.kernel.errors import AppError


IDENTIFIER = {'type':'string','minLength':1,'maxLength':64,
              'pattern':'^[A-Za-z][A-Za-z0-9_-]{0,63}$'}
TEXT = {'type':'string','minLength':1,'maxLength':160}
PART = {'type':'object','additionalProperties':False,'required':['id','role','representation'],
    'properties':{'id':IDENTIFIER,'role':{'type':'string','enum':['fixed','moving']},
        'representation':{'type':'string','enum':['indexed_mesh','primitive','assembly']}}}
MATERIAL = {'type':'object','additionalProperties':False,'required':['id','purpose'],
    'properties':{'id':IDENTIFIER,'purpose':TEXT}}
TEXTURE = {'type':'object','additionalProperties':False,'required':['material_id','channel','purpose'],
    'properties':{'material_id':IDENTIFIER,'channel':{'type':'string','enum':[
        'base_color','metallic_roughness','normal','occlusion','emissive']},'purpose':TEXT}}
ANIMATION = {'type':'object','additionalProperties':False,
    'required':['id','part_ids','kind','duration_seconds'],
    'properties':{'id':IDENTIFIER,'part_ids':{'type':'array','minItems':1,'maxItems':100,
        'items':IDENTIFIER},'kind':{'type':'string','enum':[
            'button_press','joystick_tilt','rigid_open_close','custom_rigid']},
        'duration_seconds':{'type':'number','minimum':0.01,'maximum':30}}}
ASSET_INTENT_SCHEMA = {'type':'object','additionalProperties':False,
    'required':['version','name','representation','triangle_budget','parts','materials',
                'textures','animations'],
    'properties':{'version':{'type':'integer','enum':[1]},'name':TEXT,
        'representation':{'type':'string','enum':['indexed_mesh','explicit_primitives','blockout']},
        'triangle_budget':{'type':'integer','minimum':1,'maximum':100000},
        'parts':{'type':'array','minItems':1,'maxItems':100,'items':PART},
        'materials':{'type':'array','maxItems':256,'items':MATERIAL},
        'textures':{'type':'array','maxItems':128,'items':TEXTURE},
        'animations':{'type':'array','maxItems':32,'items':ANIMATION}}}


def _fail(message,kind='invalid_input'):
    raise AppError(kind,message)


def _identifier(value):
    return isinstance(value,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}',value) is not None


def _text(value,limit):
    if (not isinstance(value,str) or not 1<=len(value)<=limit or
            any(ord(char)<32 for char in value) or '://' in value or '\\' in value or
            value.lower().startswith(('res:','file:')) or re.match(r'^[A-Za-z]:',value)):
        return False
    return True


def validate(intent):
    """Validate and detach a metadata-only intent; paths and executable operations are absent."""
    required={'version','name','representation','triangle_budget','parts','materials',
              'textures','animations'}
    if (not isinstance(intent,dict) or set(intent)!=required or
            type(intent['version']) is not int or intent['version']!=1):
        _fail('asset_intent должен соответствовать версии 1 и точной схеме.')
    if (not _text(intent['name'],160) or intent['representation'] not in
            ('indexed_mesh','explicit_primitives','blockout') or
            type(intent['triangle_budget']) is not int or
            not 1<=intent['triangle_budget']<=100000):
        _fail('Некорректны имя, представление или бюджет asset_intent.')
    arrays=(('parts',1,100),('materials',0,256),('textures',0,128),('animations',0,32))
    for key,minimum,maximum in arrays:
        value=intent[key]
        if not isinstance(value,list) or not minimum<=len(value)<=maximum:
            _fail(f'asset_intent.{key} должен содержать от {minimum} до {maximum} записей.')
    part_ids=[]
    for part in intent['parts']:
        if (not isinstance(part,dict) or set(part)!={'id','role','representation'} or
                not _identifier(part['id']) or part['role'] not in ('fixed','moving') or
                part['representation'] not in ('indexed_mesh','primitive','assembly')):
            _fail('Некорректное описание части asset_intent.')
        if intent['representation']=='indexed_mesh' and part['representation']=='primitive':
            _fail('В режиме indexed_mesh primitive-части не допускаются.')
        part_ids.append(part['id'])
    if len(set(part_ids))!=len(part_ids):
        _fail('ID частей asset_intent должны быть уникальны.')
    material_ids=[]
    for material in intent['materials']:
        if (not isinstance(material,dict) or set(material)!={'id','purpose'} or
                not _identifier(material['id']) or not _text(material['purpose'],160)):
            _fail('Некорректное описание материала asset_intent.')
        material_ids.append(material['id'])
    if len(set(material_ids))!=len(material_ids):
        _fail('ID материалов asset_intent должны быть уникальны.')
    slots=[]
    for texture in intent['textures']:
        if (not isinstance(texture,dict) or set(texture)!={'material_id','channel','purpose'} or
                texture['material_id'] not in material_ids or texture['channel'] not in
                ('base_color','metallic_roughness','normal','occlusion','emissive') or
                not _text(texture['purpose'],160)):
            _fail('Некорректный texture slot: задаются только материал, канал и цель, не путь к файлу.')
        slots.append((texture['material_id'],texture['channel']))
    if len(set(slots))!=len(slots):
        _fail('Texture slots asset_intent должны быть уникальны.')
    animation_ids=[]
    for clip in intent['animations']:
        if (not isinstance(clip,dict) or set(clip)!={'id','part_ids','kind','duration_seconds'} or
                not _identifier(clip['id']) or clip['kind'] not in
                ('button_press','joystick_tilt','rigid_open_close','custom_rigid') or
                not isinstance(clip['part_ids'],list) or not 1<=len(clip['part_ids'])<=100 or
                any(not _identifier(part_id) or part_id not in part_ids for part_id in clip['part_ids']) or
                len(set(clip['part_ids']))!=len(clip['part_ids']) or
                isinstance(clip['duration_seconds'],bool) or
                not isinstance(clip['duration_seconds'],(int,float)) or
                not math.isfinite(clip['duration_seconds']) or
                not 0.01<=clip['duration_seconds']<=30):
            _fail('Некорректное описание rigid animation intent.')
        animation_ids.append(clip['id'])
    if len(set(animation_ids))!=len(animation_ids):
        _fail('ID animation intents должны быть уникальны.')
    return deepcopy(intent)


def check_offer(intent,document,summary,base_document):
    """Require declared deliverables to exist; planned files remain unavailable."""
    if intent['textures']:
        _fail('Texture asset handoff is not implemented; this draft cannot be offered as complete.',
              'unavailable')
    elements={row['id']:row for row in document['elements']}
    expected={row['id']:row for row in intent['parts']}
    for part_id,part in expected.items():
        element=elements.get(part_id)
        if element is None:
            _fail(f"Объявленная часть '{part_id}' отсутствует в draft.",'unavailable')
        allowed={'indexed_mesh':('mesh',),'primitive':('box','cylinder'),'assembly':('group',)}
        if element['type'] not in allowed[part['representation']]:
            _fail(f"Часть '{part_id}' не соответствует заявленному представлению.",'unavailable')
    base_ids={row['id'] for row in base_document['elements']}
    if intent['representation']=='indexed_mesh':
        created={row['id']:row for row in document['elements'] if row['id'] not in base_ids}
        if any(row['type'] in ('box','cylinder') for row in created.values()):
            _fail('Mesh-first asset не может содержать новые engine primitives.','unavailable')
        if any(row['type']!='group' and id not in expected for id,row in created.items()):
            _fail('Все новые mesh части должны быть перечислены в asset_intent.','unavailable')
    actual_materials={row['id'] for row in document['materials']}
    if any(row['id'] not in actual_materials for row in intent['materials']):
        _fail('Объявленный материал отсутствует в authored model.','unavailable')
    if summary['triangles']>intent['triangle_budget']:
        _fail('Draft превышает заявленный triangle budget.','unavailable')
    base_clips={clip['id']:clip for clip in base_document.get('animations',[])}
    clips={clip['id']:clip for clip in document.get('animations',[])}
    expected_clips={clip['id']:clip for clip in intent['animations']}
    changed={id for id in base_clips.keys()|clips.keys() if base_clips.get(id)!=clips.get(id)}
    if changed-set(expected_clips):
        _fail('Каждый новый или изменённый rigid clip должен быть объявлен в asset_intent.','unavailable')
    for target in intent['animations']:
        clip=clips.get(target['id'])
        if (clip is None or clip['kind']!=target['kind'] or
                abs(clip['duration_seconds']-target['duration_seconds'])>1e-6 or
                {track['element_id'] for track in clip['tracks']}!=set(target['part_ids'])):
            _fail(f"Заявленная анимация '{target['id']}' отсутствует или не соответствует intent.",'unavailable')
