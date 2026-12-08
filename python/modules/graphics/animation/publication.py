"""Animation source/atlas/SpriteFrames export through publication.files."""
import json
import math
from hashlib import sha256

from python.formats import png
from python.kernel.paths import normalize_rel
from python.modules.graphics.shared.raster import composite
from .commands import fail, get, state
from .serialization import canonical, parse


FIELDS = {
    'publish_prepare': {'identity', 'expected_revision', 'request_id', 'path'},
    'publish_list': {'identity'},
    'publish_preview': {'identity', 'plan_id', 'digest', 'path', 'side', 'offset', 'limit'},
    'publish_confirm': {'identity', 'expected_revision', 'request_id', 'plan_id', 'digest', 'approved'},
    'publish_rollback': {'identity', 'expected_revision', 'request_id', 'plan_id', 'digest'},
}


def target_path(value):
    if (not isinstance(value, str) or not value.startswith('res://')
            or not value.endswith('.gaanimation.json') or len(value) > 240
            or normalize_rel(value[6:]) != value[6:] or any(c in value for c in '\r\n')):
        fail('Выберите нормализованный res://-путь с расширением .gaanimation.json (до 240 символов).')
    return value


def _quoted(value):
    return json.dumps(value, ensure_ascii=False)


def _atlas(document):
    width, height = document['width'], document['height']
    frames = document['frames']
    columns = min(len(frames), max(1, 256 // width))
    rows = math.ceil(len(frames) / columns)
    atlas_width, atlas_height = columns * width, rows * height
    pixels = bytearray(atlas_width * atlas_height * 4)
    regions = []
    for index, frame in enumerate(frames):
        raw = composite(frame['image'])
        ox, oy = (index % columns) * width, (index // columns) * height
        for y in range(height):
            start = ((oy + y) * atlas_width + ox) * 4
            pixels[start:start + width * 4] = raw[y * width * 4:(y + 1) * width * 4]
        regions.append((frame, ox, oy))
    return png.encode(atlas_width, atlas_height, bytes(pixels)), regions


def _sprite_frames(document, atlas_path, regions):
    lines = ['[gd_resource type="SpriteFrames" load_steps=%d format=3]\n' % (len(regions) + 2),
             '[ext_resource type="Texture2D" path=%s id="1"]\n' % _quoted(atlas_path)]
    for index, (_, x, y) in enumerate(regions, 1):
        lines.extend(['\n[sub_resource type="AtlasTexture" id="atlas_frame_%d"]\n' % index,
                      'atlas = ExtResource("1")\n',
                      'region = Rect2(%d, %d, %d, %d)\n' % (x, y, document['width'], document['height'])])
    frame_rows = ',\n'.join('{"duration": %.6f, "texture": SubResource("atlas_frame_%d")}' %
        (frame['duration_ms'] / 1000.0, index) for index, (frame, _, _) in enumerate(regions, 1))
    lines.extend(['\n[resource]\n', 'animations = [{\n', '"frames": [%s],\n' % frame_rows,
                  '"loop": %s,\n' % ('true' if document['loop'] else 'false'),
                  '"name": &"default",\n', '"speed": 1.0\n', '}]\n'])
    return ''.join(lines).encode('utf-8')


def _scene(sprite_path):
    return ('[gd_scene load_steps=2 format=3]\n\n'
            '[ext_resource type="SpriteFrames" path=%s id="1"]\n\n'
            '[node name="PixelAnimation" type="AnimatedSprite2D"]\n'
            'texture_filter = 1\n'
            'sprite_frames = ExtResource("1")\n'
            'animation = &"default"\n'
            'autoplay = "default"\n' % _quoted(sprite_path)).encode('utf-8')


def outputs(document, target):
    base = target[:-len('.gaanimation.json')]
    atlas, regions = _atlas(document)
    atlas_path, sprite_path = base + '.png', base + '.tres'
    return {target: canonical(document), atlas_path: atlas,
            sprite_path: _sprite_frames(document, atlas_path, regions),
            base + '.tscn': _scene(sprite_path)}


def _owner(session, source):
    return dict(tool='graphics_animation', identity=session.identity,
                revision=session.document['revision'], source_sha256=sha256(source).hexdigest())


def call(args, store, ctx):
    files = ctx.port('file_publication')
    action = args['action']
    before, session = get(args, store)
    plans = dict(before.get('publications', {}))
    if action == 'publish_list':
        return dict(items=[files.info(ctx, key, value['digest'], value['owner'])
                           for key, value in plans.items()])
    if action in ('publish_prepare', 'publish_confirm', 'publish_rollback'):
        if type(args['expected_revision']) is not int or args['expected_revision'] != session.document['revision']:
            fail('Анимация изменена после отображения; перечитайте её.', 'stale_plan')
        if not isinstance(args['request_id'], str): fail('Нужен request_id.')
    if action == 'publish_prepare':
        target = target_path(args['path'])
        source = canonical(session.document)
        owner = _owner(session, source)
        for previous in plans.values():
            if previous.get('request_id') == args['request_id']:
                if previous['owner'] != owner or previous['path'] != target:
                    fail('Request ID уже связан с другой публикацией.', 'conflict')
                result = files.info(ctx, previous['plan_id'], previous['digest'], owner)
                result.pop('state', None)
                return result
        if len(plans) >= 256: fail('Индекс публикаций исчерпан.', 'unavailable')

        def validate_previous(path, raw):
            if path == target and parse(raw)['id'] != session.identity['document_id']:
                fail('В целевом исходнике другая анимация.', 'conflict')

        preview = files.prepare(ctx, outputs(session.document, target), owner, args['request_id'], validate_previous)
        plans[preview['plan_id']] = dict(plan_id=preview['plan_id'], digest=preview['digest'],
            owner=owner, path=target, request_id=args['request_id'])
        store.save(session.identity['document_id'], store.digest(before), dict(before, publications=plans))
        return preview
    plan = plans.get(args['plan_id'])
    if not plan or plan['digest'] != args['digest']:
        fail('Чужой план публикации или изменён digest.', 'conflict')
    owner = plan['owner']
    if action == 'publish_preview':
        return files.preview(ctx, args['plan_id'], args['digest'], owner, args['path'], args['side'],
                             args['offset'], args['limit'])
    if owner['identity'] != session.identity:
        fail('План принадлежит другой сессии анимации.', 'conflict')
    if action == 'publish_confirm' and owner['source_sha256'] != sha256(canonical(session.document)).hexdigest():
        fail('Анимация изменена после preview; подготовьте новый план.', 'stale_plan')
    if action == 'publish_confirm':
        receipt = files.confirm(ctx, args['plan_id'], args['digest'], owner, args['approved'])
        if receipt['state'] != 'COMMITTED': return dict(state(before, session), receipt=receipt)
        after = dict(before, dirty=False, source_path=plan['path'])
    else:
        receipt = files.rollback(ctx, args['plan_id'], args['digest'], owner)
        after = dict(before, dirty=True)
    store.save(session.identity['document_id'], store.digest(before), after)
    return dict(state(after, session), receipt=receipt)
