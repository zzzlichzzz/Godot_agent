"""Workspace binding; declared publication/funnel ports own file policy and effects."""
from hashlib import sha256
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.kernel.paths import normalize_rel
from python.formats.glb import encode as encode_glb
from .commands import fail, get, opaque, state
from .safety import gate
from .preview import output as preview_output

FIELDS = {
    'open':{'request_id','chat_id','path'},
    'publish_prepare':{'identity','expected_revision','request_id','path'},
    'publish_groups':{'identity'},
    'publish_list':{'identity'},
    'publish_preview':{'identity','plan_id','digest','path','side','offset','limit'},
    'publish_confirm':{'identity','expected_revision','request_id','plan_id','digest','approved'},
    'publish_rollback':{'identity','expected_revision','request_id','plan_id','digest'},
}


def source_path(value):
    if (not isinstance(value,str) or not value.startswith('res://') or not value.endswith('.gamodel.json')
            or len(value)>240 or normalize_rel(value[6:])!=value[6:]):
        fail('Выберите нормализованный res://-путь с расширением .gamodel.json (до 240 символов).')
    return value


def gated(plan):
    # No current gated plan can be prepared. Keep an eventual/unsupported stored
    # request from being silently downgraded by replay, reprepare or confirmation.
    return 'safety_request' in plan or 'safety_request' in plan['owner']


def opened(args, core, store, ctx, files):
    target = source_path(args['path'])
    request, chat = opaque(args['request_id']), opaque(args['chat_id'])
    document = core.parse(files.read(ctx,target))
    old = store.load(document['model_id'])
    creation = dict(request_id=request,chat_id=chat,action='open',path=target,
                    source_sha256=sha256(core.serialize(document)).hexdigest())
    if old and old.get('creation')==creation:
        return state(core,old,core.restore(old['session']))
    if old and not old['session']['closed']:
        fail('Эта модель уже открыта; используйте Восстановить.', 'conflict')
    active = [id for id in store.ids() if not store.load(id)['session']['closed']]
    if len(active)>=8:
        fail('Лимит: 8 рабочих сессий. Закройте ненужные.', 'unavailable')
    session_id = 'session_'+sha256((store.project_id+':'+chat+':'+request).encode()).hexdigest()[:32]
    session = core.session(document,dict(project_id=store.project_id,chat_id=chat,session_id=session_id,
                                          model_id=document['model_id']))
    checkpoint = dict(session=core.checkpoint(session),dirty=False,
        creation=creation,source_path=target,
        saved_digest=sha256(core.serialize(document)).hexdigest())
    if old and old['session']['identity']['chat_id']==chat:
        checkpoint['publications'] = old.get('publications',{})
    store.save(document['model_id'],store.digest(old) if old else None,checkpoint)
    return state(core,checkpoint,session)


def publication(args, core, store, ctx):
    action = args.get('action')
    required = {'action'}|FIELDS.get(action,set())
    optional = {'merge_groups','safety_request','include_glb','include_preview'} if action=='publish_prepare' else set()
    if action not in FIELDS or not required<=set(args) or set(args)-required-optional:
        fail('Неверные поля файлового действия моделирования.')
    files = ctx.port('file_publication')
    if action=='open':
        return opened(args,core,store,ctx,files)
    before, session = get(args,core,store)
    plans = dict(before.get('publications',{}))
    if action=='publish_groups':
        return dict(revision=session.document['revision'],items=ctx.port('modeling_compiler').choices(core,session.document))
    if action=='publish_list':
        digest = sha256(core.serialize(session.document)).hexdigest()
        items = []
        for id, plan in plans.items():
            row = files.info(ctx,id,plan['digest'],plan['owner'])
            row['confirmation_available'] = (row['state']=='PREPARED' and
                not gated(plan) and plan['owner']['identity']==session.identity and
                plan['owner']['source_sha256']==digest)
            if plan.get('optimization'): row['optimization'] = plan['optimization']
            if row['state']=='PREPARED' and not row['confirmation_available']:
                row['reprepare'] = dict(path=plan['path'],merge_groups=plan['owner'].get('static_groups',[]))
                if plan.get('include_glb'): row['reprepare']['include_glb'] = True
                row['reprepare']['include_preview'] = plan.get('include_preview',False)
                if gated(plan):
                    row['reprepare']['safety_request'] = plan.get('safety_request',plan['owner'].get('safety_request'))
            items.append(row)
        return dict(items=items)
    if action in ('publish_prepare','publish_confirm','publish_rollback'):
        opaque(args['request_id'])
        if type(args['expected_revision']) is not int or args['expected_revision']!=session.document['revision']:
            fail('Документ изменён после отображения; перечитайте его.', 'stale_plan')
    if action=='publish_prepare':
        include_glb = args.get('include_glb',False)
        if type(include_glb) is not bool:
            fail('include_glb must be an explicit boolean.')
        include_preview = args.get('include_preview',False)
        if type(include_preview) is not bool:
            fail('include_preview must be an explicit boolean.')
        if 'safety_request' in args:
            gate(args,core,session,store,ctx)
        if any(p.get('request_id')==args['request_id'] and gated(p) for p in plans.values()):
            fail('Safety-план требует повторной квалификации и renderer attestation.', 'unavailable')
        target = source_path(args['path'])
        scene_path = target[:-len('.gamodel.json')]+'.tscn'
        files.check_path(ctx,target)
        files.check_path(ctx,scene_path)
        glb_path = target[:-len('.gamodel.json')]+'.glb' if include_glb else None
        if glb_path is not None: files.check_path(ctx,glb_path)
        viewer = preview_output(session.document,scene_path) if include_preview else None
        if viewer is not None: files.check_path(ctx,viewer[0])
        source = core.serialize(session.document)
        if len(source)>READ_TEXT_MAX_BYTES:
            fail('Исходник превышает существующий файловый лимит; экспорт не запускался.')
        owner = dict(tool='modeling_workspace',identity=session.identity,revision=session.document['revision'],
                     source_sha256=sha256(source).hexdigest(),include_glb=include_glb)
        if include_preview: owner['include_preview'] = True
        compiler = ctx.port('modeling_compiler')
        groups = compiler.groups(core,session.document,args.get('merge_groups',[]))
        if groups: owner['static_groups'] = groups
        for id, previous in plans.items():
            if previous.get('request_id')==args['request_id']:
                if previous['owner']!=owner or previous['path']!=target:
                    fail('Request ID уже связан с другой публикацией.', 'conflict')
                result = files.info(ctx,id,previous['digest'],owner)
                result.pop('state')
                if previous.get('optimization'): result['optimization'] = previous['optimization']
                return result
        def validate_previous(path, raw):
            if path==target and core.parse(raw)['model_id']!=session.identity['model_id']:
                fail('В целевом исходнике другая модель; выберите новый путь.', 'conflict')
        if len(plans)>=256 and not any(p.get('request_id')==args['request_id'] for p in plans.values()):
            fail('Индекс публикаций сессии исчерпан; переоткройте сохранённый исходник.', 'unavailable')
        spec = compiler.compile(core,session.document,groups)
        scene = ctx.port('modeling_scene').serialize(spec)
        outputs = {target:source,scene_path:scene}
        if viewer is not None: outputs[viewer[0]] = viewer[1]
        if include_glb:
            texture_paths = sorted({row['texture']['path'] for row in spec['materials']
                                    if isinstance(row.get('texture'),dict)})
            texture_bytes, total = {}, 0
            for path in texture_paths:
                raw = files.read(ctx,path)
                total += len(raw)
                if total > READ_TEXT_MAX_BYTES:
                    fail('Referenced PNG bytes exceed the existing bounded file-read limit.')
                texture_bytes[path] = raw
            try:
                outputs[glb_path] = encode_glb(spec,texture_bytes,max_bytes=READ_TEXT_MAX_BYTES)
            except (ValueError,TypeError,KeyError) as exc:
                fail('GLB export refused: '+str(exc))
        preview = files.prepare(ctx,outputs,owner,args['request_id'],validate_previous)
        # Journal maps are canonicalized by key; retries must return the same order.
        preview['files'].sort(key=lambda row:row['path'])
        plans[preview['plan_id']] = dict(digest=preview['digest'],owner=owner,path=target,
            request_id=args['request_id'],include_glb=include_glb,include_preview=include_preview)
        if spec.get('optimization'):
            plans[preview['plan_id']]['optimization'] = spec['optimization']
            preview['optimization'] = spec['optimization']
        after = dict(before,publications=plans)
        store.save(session.identity['model_id'],store.digest(before),after)
        return preview
    plan = plans.get(args['plan_id'])
    if not plan or plan['digest']!=args['digest']:
        fail('План не принадлежит этой рабочей модели или digest изменён.', 'conflict')
    owner = plan['owner']
    if action=='publish_preview':
        return files.preview(ctx,args['plan_id'],args['digest'],owner,args['path'],args['side'],args['offset'],args['limit'])
    if action=='publish_confirm':
        if gated(plan):
            fail('Safety-план не имеет независимого renderer attestation; подтверждение недоступно.', 'unavailable')
        if owner['identity']!=session.identity or owner['source_sha256']!=sha256(core.serialize(session.document)).hexdigest():
            fail('После preview модель изменена или переоткрыта; постройте новый план.', 'stale_plan')
        receipt = files.confirm(ctx,args['plan_id'],args['digest'],owner,args['approved'])
        if receipt['state']!='COMMITTED':
            return dict(state(core,before,session),receipt=receipt)
        after = dict(before,dirty=False,source_path=plan['path'],saved_digest=owner['source_sha256'])
    else:
        receipt = files.rollback(ctx,args['plan_id'],args['digest'],owner)
        after = dict(before,dirty=True)
    store.save(session.identity['model_id'],store.digest(before),after)
    return dict(state(core,after,session),receipt=receipt)
