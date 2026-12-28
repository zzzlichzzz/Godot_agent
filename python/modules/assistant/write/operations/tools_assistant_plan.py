"""Public schema for file transactions and native actions."""
from dataclasses import replace

from ...shared.file_proposals import OPERATIONS
from ..domain.native_schema import ACTION
from ..domain.packages import SCENE_BATCH_LIMIT, SCENE_LIMIT, STRUCTURAL_LIMIT
from ..domain.request_shape import INPUT_HINT
from .common_tool_defs import PLAN_RESULT, spec

_BASE = spec('assistant_plan', 'Предпросмотр без записи. Передайте operations=[{"patch_file":{"path":"res://...",'
             '"search":"...","replace":"..."}}] для текстовых правок или action для нативных действий '
             '(см. варианты create_scene, edit_scene и другие). В action.action="transaction" операции '
             'имеют плоскую форму {"action":"patch_file","path":"res://...",...} (до 30 операций). '
             'Текст patch_file.search должен встречаться ровно один раз. Для .tscn используйте create_scene/edit_scene. '
             'Для пакета нужны plan.steps, для одной команды — project_command.command. '
               f'Для create_scene/edit_scene — до {SCENE_BATCH_LIMIT} операций с полем op; после {SCENE_LIMIT} '
              'операций сервер создаёт отдельные package stages с отдельным preview и подтверждением; '
              f'для edit_resource/edit_project_settings — до {STRUCTURAL_LIMIT}. '
              'Для instantiate_scene используйте create_scene или edit_scene; в смешанном plan этот вид операции недоступен. '
             'В set_node_property передайте value:null, чтобы очистить nullable-свойство, '
             'например material_override; для остальных значений используйте tagged форму. '
             'Не изменяйте project.godot через patch_file. Для удаления автозагрузки задайте '
             'action={"action":"edit_project_settings","operations":[{"op":"remove_autoload","name":"Name"}]}. '
             'Для .py и .json проверяется синтаксис итогового содержимого, без исполнения Python. '
             'На верхнем уровне выберите ровно одно из action и operations; примеры полных вызовов — в inputSchema.examples. '
             'Применение — через assistant_confirm '
             'с plan_id и digest. Текстовые правки в рамках разрешённой пользователем задачи '
             'в текущем чате подтверждаются без повторного согласия на каждый diff; '
             'без такого разрешения сначала спросите пользователя.',
             {'action': ACTION, 'operations': OPERATIONS}, [], PLAN_RESULT)
EXAMPLES = [
    {'action': {'action': 'create_file', 'path': 'res://preview_only.txt',
                'content': 'Preview only'}},
    {'operations': [{'create_file': {'path': 'res://preview_only.txt',
                                     'content': 'Preview only'}}]},
    {'action': {'action': 'transaction', 'operations': [
        {'action': 'create_file', 'path': 'res://preview_only.txt', 'content': 'Preview only'}]}},
    {'action': {'action': 'plan', 'steps': [
        {'action': 'create_file', 'path': 'res://preview_only.txt', 'content': 'Preview only'},
        {'action': 'edit_project_settings', 'operations': [
            {'op': 'add_input_action', 'name': 'preview_only'}]}]}},
]
TOOL = replace(_BASE, args=dict(_BASE.args, minProperties=1, maxProperties=1, examples=EXAMPLES),
               invalid_input_hint=INPUT_HINT)
