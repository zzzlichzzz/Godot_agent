"""Graphics sources, PNG and native Godot resources through the shared publication port."""
from hashlib import sha256
import json
from python.formats import png
from python.kernel.paths import normalize_rel
from .domain.document import identifier, new_document, packed
from .serialization import canonical, parse
from .domain.raster import composite
from .session import Session, restore

FIELDS = dict(open={'request_id', 'chat_id', 'path'}, import_png={'request_id', 'chat_id', 'path'},
    publish_prepare={'identity', 'expected_revision', 'request_id', 'path'}, publish_list={'identity'},
    publish_preview={'identity', 'plan_id', 'digest', 'path', 'side', 'offset', 'limit'},
    publish_confirm={'identity', 'expected_revision', 'request_id', 'plan_id', 'digest', 'approved'},
    publish_rollback={'identity', 'expected_revision', 'request_id', 'plan_id', 'digest'})


def target_path(value, suffix):
    from .commands import fail
    if (not isinstance(value, str) or not value.startswith('res://') or not value.endswith(suffix)
            or len(value) > 240 or normalize_rel(value[6:]) != value[6:] or any(c in value for c in '\r\n')):
        fail('Выберите нормализованный res://-путь '+suffix+' (до 240 символов).')
    return value


def outputs(document, target):
    """Data-only Godot resources; paths quoted as resource strings, no user script."""
    base = target[:-len('.gagraphics.json')]
    texture = json.dumps(base+'.png', ensure_ascii=False)
    sprite = ('[gd_scene load_steps=2 format=3]\n\n[ext_resource type="Texture2D" path='+texture+
        ' id="1"]\n\n[node name="PixelSprite" type="Sprite2D"]\ntexture_filter = 1\ntexture = ExtResource("1")\n')
    material = ('[gd_resource type="StandardMaterial3D" load_steps=2 format=3]\n\n'+
        '[ext_resource type="Texture2D" path='+texture+' id="1"]\n\n[resource]\n'+
        'texture_filter = 0\nalbedo_texture = ExtResource("1")\ntransparency = 1\n')
    return {target: canonical(document), base+'.png': png.encode(document['width'], document['height'], composite(document)),
            base+'.tscn': sprite.encode('utf-8'), base+'.tres': material.encode('utf-8')}


def opened(args, store, ctx):
    from .commands import fail, state
    files = ctx.port('file_publication')
    importing = args['action'] == 'import_png'
    path = target_path(args['path'], '.png' if importing else '.gagraphics.json')
    request, chat = identifier(args['request_id']), identifier(args['chat_id'])
    raw = files.read(ctx, path)
    suffix = sha256((store.project_id+':'+chat+':'+request).encode()).hexdigest()[:32]
    if importing:
        try:
            width, height, pixels = png.decode(raw)
        except ValueError:
            fail('PNG повреждён или не поддерживается: нужен 8-битный PNG без interlace, 1–256 px.')
        doc = new_document('art_'+suffix, path.rsplit('/', 1)[-1][:-4], width, height)
        doc['layers'][0]['pixels'] = packed(pixels)
    else: doc = parse(raw)
    creation = dict(request_id=request, chat_id=chat, action=args['action'], path=path, source_sha256=sha256(raw).hexdigest())
    previous = store.load(doc['id'])
    if previous and previous['creation'] == creation and not previous['session']['closed']:
        return state(previous, restore(previous['session']))
    if previous and not previous['session']['closed']: fail('Документ уже открыт: используйте Восстановить.', 'conflict')
    if sum(not store.load(k)['session']['closed'] for k in store.ids()) >= 8: fail('Лимит восьми сессий.', 'unavailable')
    session = Session(doc, dict(project_id=store.project_id, chat_id=chat, session_id='graphics_'+suffix, document_id=doc['id']))
    checkpoint = dict(session=session.checkpoint(), creation=creation, dirty=importing, source_path='' if importing else path)
    if previous and previous['session']['identity']['chat_id'] == chat:
        checkpoint['publications'] = previous.get('publications', {})
    store.save(doc['id'], store.digest(previous) if previous else None, checkpoint)
    return state(checkpoint, session)


def call(args, store, ctx):
    from .commands import fail, get, state
    action = args['action']; files = ctx.port('file_publication')
    if action in ('open', 'import_png'): return opened(args, store, ctx)
    before, session = get(args, store); plans = dict(before.get('publications', {}))
    if action == 'publish_list': return dict(items=[files.info(ctx, k, p['digest'], p['owner']) for k, p in plans.items()])
    if action != 'publish_preview':
        identifier(args['request_id']); session._revision(args['expected_revision'])
    source_hash = sha256(canonical(session.document)).hexdigest()
    if action == 'publish_prepare':
        target = target_path(args['path'], '.gagraphics.json')
        owner = dict(tool='graphics_workspace', identity=session.identity, revision=session.document['revision'], source_sha256=source_hash)
        for key, previous in plans.items():
            if previous['request_id'] == args['request_id']:
                if previous['owner'] != owner or previous['path'] != target: fail('Publication request ID reused.', 'conflict')
                result = files.info(ctx, key, previous['digest'], owner); result.pop('state'); return result
        if len(plans) >= 256: fail('Индекс публикаций исчерпан; переоткройте исходник.', 'unavailable')
        def validate_previous(path, raw):
            if path == target and parse(raw)['id'] != session.identity['document_id']:
                fail('В целевом исходнике другой рисунок: выберите новый путь.', 'conflict')
        result = files.prepare(ctx, outputs(session.document, target), owner, args['request_id'], validate_previous)
        plans[result['plan_id']] = dict(owner=owner, digest=result['digest'], path=target, request_id=args['request_id'])
        store.save(session.identity['document_id'], store.digest(before), dict(before, publications=plans))
        return result
    plan = plans.get(args['plan_id'])
    if not plan or plan['digest'] != args['digest']: fail('Чужой план публикации или изменён digest.', 'conflict')
    owner = plan['owner']
    if action == 'publish_preview':
        return files.preview(ctx, args['plan_id'], args['digest'], owner, args['path'], args['side'], args['offset'], args['limit'])
    if action == 'publish_confirm':
        if owner['identity'] != session.identity or owner['source_sha256'] != source_hash:
            fail('Рисунок изменён после preview: подготовьте новый план.', 'stale_plan')
        receipt = files.confirm(ctx, args['plan_id'], args['digest'], owner, args['approved'])
        if receipt['state'] != 'COMMITTED': return dict(state(before, session), receipt=receipt)
        after = dict(before, dirty=False, source_path=plan['path'])
    else:
        receipt = files.rollback(ctx, args['plan_id'], args['digest'], owner)
        after = dict(before, dirty=True)
    store.save(session.identity['document_id'], store.digest(before), after)
    return dict(state(after, session), receipt=receipt)
