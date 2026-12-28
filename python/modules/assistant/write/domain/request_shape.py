"""Safe, shared guidance for the public assistant_plan argument envelope."""
from python.kernel.errors import AppError
from python.kernel.schema import validate

from ...shared.file_proposals import TEXT
from .native_schema import CHECKS, SUMMARY, TEXT_ACTIONS


INPUT_HINT = (
    "Передайте ровно одно поле: action (объект с action.action) или operations "
    "(список обёрток вида {create_file:{path,content}}). В transaction используйте "
    "плоские текстовые операции с action внутри action.operations; structural-действия "
    "допустимы только в plan.steps. Исправьте action.action, operations[0] или plan.steps "
    "по полному запросу из inputSchema.examples."
)


def transaction_shape(action):
    """Reject a malformed or non-text transaction before opening any port."""
    if not isinstance(action, dict) or action.get("action") != "transaction":
        return
    if set(action) - {"action", "operations", "checks", "summary"}:
        raise _invalid("transaction содержит неизвестное поле")
    operations = action.get("operations")
    if not isinstance(operations, list) or not 1 <= len(operations) <= 30:
        raise _invalid("transaction должен содержать от 1 до 30 текстовых операций")
    summary = action.get("summary")
    if summary is not None and validate({"summary": summary}, {
            "type": "object", "properties": SUMMARY, "additionalProperties": False}):
        raise _invalid("transaction summary имеет неверную форму")
    checks = action.get("checks")
    if checks is not None and validate(checks, CHECKS):
        raise _invalid("transaction checks имеют неверную форму")
    for operation in operations:
        kind = operation.get("action") if isinstance(operation, dict) else None
        schema = TEXT_ACTIONS.get(kind) if isinstance(kind, str) else None
        if schema is None or validate(operation, schema):
            raise _invalid("transaction принимает только полные плоские create_file, patch_file и move_file")


def _invalid(message):
    return AppError("invalid_input", message,
                    hint=INPUT_HINT)
