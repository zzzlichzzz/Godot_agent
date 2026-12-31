"""ToolSpec is the public contract; its generated artifact is never hand-edited."""
from python.kernel.tool_spec import ToolSpec

from .domain.core import DEFAULT_BUDGET, LIMITS

ASK = ToolSpec(
    name="ask",
    description=("Компактная справка о проекте: релевантная карта кода, структура, "
                 "точные фрагменты, вызовы и сигналы. Для C# укажите имя метода, Тип.Метод или путь .cs. "
                 "Для поиска в GDScript и C# можно описать "
                 "действие и объект по-русски или по-английски (захват уступа, подъём по лестнице, "
                  "удаление блока, сохранение поз, прыжок с земли, получение урона, сохранение инвентаря). "
                  "Для ввода или анимации укажите это явно. Например: jump input. "
                  "Запросы об управлении показывают имена действий из Input Map; вычисляемые во время "
                  "выполнения имена действий явно отмечаются как неопределённые. "
                  "Сверяйте найденные функции с кодом. Файлы проекта только читаются."),
    args={"type": "object", "properties": {
        "query": {"type": "string", "minLength": 1,
                  "description": "Описание механики, имя, термин кода или путь проекта."},
        "budget_chars": {"type": "integer", "default": DEFAULT_BUDGET,
                         "description": "Бюджет символов; нативный нижний порог 400."}},
        "required": ["query"], "additionalProperties": False},
    result={"type": "string"},
    effects="read", idempotent=True,
    errors=("invalid_input", "not_found", "denied"), availability="*",
    cost="bounded", limits=LIMITS,
)
TOOLS = (ASK,)
