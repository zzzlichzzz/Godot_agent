"""Advertise native payloads; the native preparer still checks their semantics."""
from ...shared.file_proposals import OPERATIONS, TEXT
from .packages import (BOOL, FILES, SCENE, SCENE_BATCH_LIMIT, SCENE_LIMIT, SETTINGS, STRING, STRUCTURAL,
                       STRUCTURAL_LIMIT, obj)


def options(*values):
    return dict(type='string', enum=list(values))


def array(items, maximum, minimum=0):
    return dict(type='array', items=items, minItems=minimum, maxItems=maximum)


def tagged(field, name, fields, optional=None):
    return obj({field: options(name), **fields}, optional)


def choices(variants):
    return dict(type='object', oneOf=list(variants))


def ops(variants, minimum=1, maximum=STRUCTURAL_LIMIT):
    return array(choices(dict(schema, properties=dict(op=options(name), **schema['properties']),
                              required=['op', *schema['required']])
                         for name, schema in variants.items()), maximum, minimum)


SUMMARY = {'summary': dict(type='string', maxLength=500)}
PATH = dict(STRING, description='Точный путь res:// в проекте.')
SCENE_PATH = dict(PATH, description='Точный путь res:// к текстовой .tscn.')
NODE_PATH = dict(STRING, description='Путь относительно корня сцены: "." или, например, "Parent/Child".')
SCRIPT_PATH = dict(PATH, description='Путь res:// к существующему скрипту .gd.')
ROOT = obj(dict(name=STRING, type=dict(STRING, description='Встроенный класс узла Godot, например Node2D.')),
           dict(script=SCRIPT_PATH))
NUMBER = {'type': 'number'}
INT = {'type': 'integer'}
POSITIVE = dict(NUMBER, exclusiveMinimum=0)
UNIT = dict(NUMBER, minimum=0, maximum=1)
LITERAL_TYPES = ('Nil', 'bool', 'int', 'float', 'String', 'StringName', 'NodePath',
                 'Vector2', 'Vector2i', 'Vector3', 'Vector3i', 'Color')
VARIANT = obj(dict(type=options(*LITERAL_TYPES, 'ResourcePath'),
                    value={'type': ['null', 'boolean', 'number', 'string', 'array'],
                           'description': ('Nil → null; bool/int/float → соответствующий тип JSON; '
                                           'String/StringName → строка; NodePath для экспортного Node-порта → цель от корня '
                                           '(node=GeneratedWorld, value=GeneratedWorld/TerrainEdits); '
                                           'для обычного NodePath → значение свойства без преобразования. Node не является tagged типом. '
                                            'ResourcePath → существующий ресурс res://, например material.tres; '
                                            'Vector2(i), Vector3(i), Color → массив из 2, 3, 4 чисел соответственно.')}))
NULLABLE_VARIANT = dict(VARIANT, type=['null', 'object'])
SCENE_OPS = {name: dict(schema, properties={key: (
     NODE_PATH if key in ('parent', 'node', 'source', 'target', 'new_parent') else
     SCRIPT_PATH if key == 'script' else
     NULLABLE_VARIANT if name == 'set_node_property' and key == 'value' else
     VARIANT if key == 'value' else prop)
     for key, prop in schema['properties'].items()}) for name, schema in SCENE.items()}
SCENE_OPS['instantiate_scene'] = obj(dict(parent=NODE_PATH, name=STRING, source_scene=SCENE_PATH))

DEVICE = dict(INT, minimum=-1, maximum=15)
EVENT = choices((
    tagged('type', 'key', dict(key=dict(STRING, description='Имя клавиши, например SPACE.')),
           dict(physical=BOOL, ctrl=BOOL, alt=BOOL, shift=BOOL, meta=BOOL)),
    tagged('type', 'mouse_button', dict(button=dict(INT, minimum=1, maximum=9))),
    tagged('type', 'joypad_button', dict(button=dict(INT, minimum=0, maximum=31)), dict(device=DEVICE)),
    tagged('type', 'joypad_motion', dict(axis=dict(INT, minimum=0, maximum=9),
           axis_value=dict(NUMBER, minimum=-1, maximum=1, description='Ненулевое значение.')), dict(device=DEVICE)),
))
SETTINGS_OPS = dict(SETTINGS, add_input_event=obj(dict(action=STRING, event=EVENT)),
    add_autoload=obj(dict(name=STRING, path=PATH)), remove_autoload=obj(dict(name=STRING)),
    set_layer_name=obj(dict(layer=options('2d_render', '2d_physics', '2d_navigation',
                                         '3d_render', '3d_physics', '3d_navigation'),
                            index=dict(INT, minimum=1, maximum=32), name=dict(type='string', maxLength=120))),
    set_display_settings=dict(obj({}, dict(
        viewport_width=dict(INT, minimum=1, maximum=16384), viewport_height=dict(INT, minimum=1, maximum=16384),
        window_mode=options('windowed', 'minimized', 'maximized', 'fullscreen', 'exclusive_fullscreen'),
        resizable=BOOL, stretch_mode=options('disabled', 'canvas_items', 'viewport'),
        stretch_aspect=options('ignore', 'keep', 'keep_width', 'keep_height', 'expand'))), minProperties=2))

RESOURCE_PATH = tagged('type', 'ResourcePath', dict(value=PATH))
RESOURCE_VALUE = choices((
    obj(dict(type=options(*LITERAL_TYPES), value=VARIANT['properties']['value'])), RESOURCE_PATH,
    tagged('type', 'NewSubresource', {'class': STRING}, dict(properties=array(obj(dict(
        property=STRING, value=dict(type='object', description='Tagged value; NewSubresource до 4 уровней.'))), 32))),
))
TARGET = array(STRING, 8)
RESOURCE_OPS = {
    'set_property': obj(dict(target=TARGET, property=STRING, value=RESOURCE_VALUE)),
    'replace_reference': obj(dict(target=TARGET, old=PATH, new=PATH,
                                  expected_count=dict(INT, minimum=1, maximum=10000))),
    'animation_add_value_track': obj(dict(path=dict(STRING, description='NodePath трека, например Mesh:visible.'),
        keys=array(obj(dict(time=dict(NUMBER, minimum=0),
        value=RESOURCE_VALUE), dict(transition=POSITIVE)), 512, 1)), dict(
        interpolation=options('nearest', 'linear', 'cubic'), update_mode=options('continuous', 'discrete', 'capture'))),
    'sprite_frames_add_animation': obj(dict(name=STRING, fps=POSITIVE, loop=BOOL,
        frames=array(obj(dict(texture=RESOURCE_PATH), dict(duration=POSITIVE)), 256, 1))),
    'theme_set_item': obj(dict(data_type=options('color', 'constant', 'font', 'font_size', 'icon', 'stylebox'),
        theme_type=STRING, name=STRING, value=RESOURCE_VALUE), dict(overwrite=BOOL)),
    'tileset_add_atlas_source': obj(dict(source_id=dict(INT, minimum=0), texture=RESOURCE_PATH,
        texture_region_size=array(dict(INT, minimum=1), 2, 2), tiles=array(array(dict(INT, minimum=0), 2, 2), 512, 1))),
}

TEXT_ACTIONS = {name: tagged('action', name, schema['properties'], SUMMARY)
                for name, schema in OPERATIONS['items']['properties'].items()}
TEXT_OPS = array(choices(TEXT_ACTIONS.values()), 30, 1)
CHECKS = array(obj(dict(type=options('parse_script', 'load_scene'), path=PATH)), 32)
SYMBOL = dict(kind=options('class_name', 'function', 'signal', 'variable', 'const', 'enum', 'enum_member'),
              declaration=dict(TEXT, description='res://path.gd:line[:column], координаты с 1.'),
              old_name=STRING, new_name=STRING)
RENAME = dict(mode=options('strict', 'probable'), allow_unverified=BOOL)
COMMAND = choices((
    tagged('type', 'create_scene_component', dict(scene=SCENE_PATH, parent=NODE_PATH, name=STRING, node_type=STRING),
           dict(script=SCRIPT_PATH, properties=array(obj(dict(name=STRING, value=VARIANT)), 12),
                signals=array(obj(dict(signal=STRING, target=NODE_PATH, method=STRING)), 8))),
    tagged('type', 'create_input_action', dict(name=STRING), dict(deadzone=UNIT, events=array(EVENT, 8))),
    tagged('type', 'register_autoload', dict(name=STRING, path=PATH)),
    tagged('type', 'rename_symbol', SYMBOL, RENAME),
    tagged('type', 'atomic_files', dict(operations=TEXT_OPS), dict(checks=CHECKS)),
))


def node_refactor(name, **fields):
    return dict(tagged('action', name, dict(scene=SCENE_PATH, **fields),
                       dict(SUMMARY, node=STRING, target_node_path=STRING)),
                anyOf=[dict(required=['target_node_path']), dict(required=['node'])])


def scene_action(name):
    create = name == 'create_scene'
    fields = dict(scene=SCENE_PATH, operations=ops(SCENE_OPS, 0 if create else 1, SCENE_BATCH_LIMIT))
    if create:
        fields['root'] = ROOT
    example = dict(action=name, scene='res://example.tscn', operations=[
        dict(op='add_node', parent='.', name='Marker', type='Marker2D')])
    if create:
        example['root'] = dict(name='Example', type='Node2D')
    instance = dict(example, operations=[dict(op='instantiate_scene', parent='.', name='Player',
                                              source_scene='res://player.tscn')])
    return dict(tagged('action', name, fields, SUMMARY), examples=[example, instance],
                 description=(f'Структурный предпросмотр .tscn: до {SCENE_BATCH_LIMIT} операций; после {SCENE_LIMIT} '
                              'операций сервер создаёт отдельные подтверждаемые package stages. instantiate_scene вставляет ссылку '
                              'на существующую PackedScene при отдельном действии, не внутри смешанного пакета.'))


def _flatten_action_schema(variants):
    """Expose one readable action object while retaining operation alternatives.

    Code Mode clients commonly turn a top-level ``oneOf`` into ``unknown``.
    The server still validates the selected action in its domain owner, so the
    public schema can advertise the union of fields directly.  Lists retain
    their operation alternatives because those are useful at the call site.
    """
    variants = tuple(variants)
    action_names = []
    properties = {}
    operation_items = []
    operation_max = 0
    for variant in variants:
        variant_properties = variant.get('properties', {})
        action = variant_properties.get('action', {})
        action_names.extend(action.get('enum', []))
        for name, schema in variant_properties.items():
            if name == 'action':
                continue
            if name == 'operations':
                operation_max = max(operation_max, int(schema.get('maxItems', 0) or 0))
                items = schema.get('items', {})
                alternatives = items.get('oneOf', [items]) if isinstance(items, dict) else []
                for item in alternatives:
                    if item not in operation_items:
                        operation_items.append(item)
                continue
            properties.setdefault(name, schema)
    properties['action'] = options(*dict.fromkeys(action_names))
    if operation_items:
        properties['operations'] = dict(
            type='array', minItems=0, maxItems=operation_max or 30,
            items=choices(tuple(operation_items)),
             description=(f'Для create_scene/edit_scene до {SCENE_BATCH_LIMIT} операций с полем `op`; после {SCENE_LIMIT} '
                          'операций действие автоматически разбивается на подтверждаемые стадии; '
                          f'для edit_resource/edit_project_settings до {STRUCTURAL_LIMIT}; '
                         'для transaction до 30 операций с полем `action`.'))
    return dict(type='object', properties=properties, required=['action'], additionalProperties=False,
                description=('Выберите одно действие. Для edit_scene нужны scene и operations, для create_scene '
                             'также root. Описание сцены передавайте в summary. Поле description относится к plan, '
                             'checks — к отдельной transaction.'))


STAGED_STEP = dict(type='object', required=['action'], properties={
    'action': options(*sorted(FILES | STRUCTURAL | {'transaction'}))},
    description=(f'До {SCENE_BATCH_LIMIT} операций в create_scene/edit_scene; после {SCENE_LIMIT} сервер создаёт отдельные '
                 f'package stages. До {STRUCTURAL_LIMIT} операций в edit_resource/edit_project_settings. '
                 'Для instantiate_scene вызовите '
                 'create_scene или edit_scene отдельно. В смешанном пакете transaction без checks, '
                 'edit_resource — только set_property, edit_project_settings — только %s; '
                 'wait_for_import недоступен. Для полного набора операций вызовите действие отдельно.')
    % ', '.join(SETTINGS))
_ACTION_VARIANTS = (
    *TEXT_ACTIONS.values(),
    tagged('action', 'transaction', dict(operations=TEXT_OPS), dict(SUMMARY, checks=dict(CHECKS,
        description='Проверки на уровне отдельной transaction, вне её operations.'))),
    tagged('action', 'plan', dict(steps=array(STAGED_STEP, 30, 1)),
           dict(description=dict(TEXT, description='Описание всего plan со steps.'), continues={'type': 'boolean', 'enum': [False]})),
    tagged('action', 'project_command', dict(command=dict(COMMAND,
        description='Только для project_command, например type=create_scene_component.')), SUMMARY),
    dict(tagged('action', 'rename_file', {}, dict(SUMMARY, path=PATH, dest=PATH, old_path=PATH, new_path=PATH,
                                                 update_references=BOOL)),
         anyOf=[dict(required=[a, b]) for a in ('path', 'old_path') for b in ('dest', 'new_path')]),
    tagged('action', 'rename_symbol', SYMBOL, dict(SUMMARY, **RENAME, rename_file=BOOL,
        exclude=dict(type='array', items=dict(TEXT, description='Место в формате res://path.gd:line[:column].')))),
    node_refactor('rename_node', new_name=STRING), node_refactor('reparent_node', new_parent=STRING),
    node_refactor('delete_node'), scene_action('create_scene'), scene_action('edit_scene'),
    tagged('action', 'edit_resource', dict(resource=dict(PATH, description='Путь res:// к существующему .tres.'),
           operations=ops(RESOURCE_OPS)), dict(SUMMARY, wait_for_import=array(PATH, 32))),
    tagged('action', 'edit_project_settings', dict(operations=ops(SETTINGS_OPS)), SUMMARY),
)
ACTION = _flatten_action_schema(_ACTION_VARIANTS)
