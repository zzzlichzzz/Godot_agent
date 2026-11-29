"""Public schema for file transactions and the legacy native action envelope."""
from dataclasses import replace

from ...shared.file_proposals import OPERATIONS
from .common_tool_defs import ACTION, PLAN_RESULT, spec

_BASE = spec('assistant_plan', 'Предпросмотр без записи. Передайте operations для правок текстовых файлов '
             'или action для существующих нативных действий. Для применения требуется явное '
             'подтверждение пользователя через assistant_confirm.',
             {'action': ACTION, 'operations': OPERATIONS}, [], PLAN_RESULT)
TOOL = replace(_BASE, args=dict(_BASE.args, minProperties=1, maxProperties=1))
