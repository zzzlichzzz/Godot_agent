"""Public schema for file transactions and native actions."""
from dataclasses import replace

from ...shared.file_proposals import OPERATIONS
from ..domain.native_schema import ACTION
from .common_tool_defs import PLAN_RESULT, spec

_BASE = spec('assistant_plan', 'Предпросмотр без записи. Передайте operations=[{"patch_file":{"path":"res://...",'
             '"search":"...","replace":"..."}}] для текстовых правок или action для нативных действий '
             '(см. варианты create_scene, edit_scene и другие). В action.action="transaction" список операций '
             'имеет плоскую форму {"action":"patch_file","path":"res://...",...}; для структурных действий '
             'используйте операции с полем op. В set_node_property передайте value:null, чтобы очистить nullable-свойство, '
             'например material_override; для остальных значений используйте tagged форму. '
             'Не изменяйте project.godot через patch_file. Для удаления автозагрузки задайте '
             'action={"action":"edit_project_settings","operations":[{"op":"remove_autoload","name":"Name"}]}. '
             'Для .py и .json проверяется синтаксис итогового содержимого, без исполнения Python. '
             'Применение — через assistant_confirm '
             'с plan_id и digest. Текстовые правки в рамках разрешённой пользователем задачи '
             'в текущем чате подтверждаются без повторного согласия на каждый diff; '
             'без такого разрешения сначала спросите пользователя.',
             {'action': ACTION, 'operations': OPERATIONS}, [], PLAN_RESULT)
TOOL = replace(_BASE, args=dict(_BASE.args, minProperties=1, maxProperties=1))
