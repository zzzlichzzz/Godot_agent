"""modules/editing/write_apply/domain/core.py - правила применения плана (ADR-0005).

Чистый домен: только вход и решения по записям WAL. Разбор самих записей —
`editing/shared/plan_log.py` (его же читает откат). Переходы: `PREPARED →
APPLYING → COMMITTED`, `ROLLING_BACK → ROLLED_BACK`, `EXPIRED`.
"""

from python.kernel.errors import AppError
from python.kernel.wal_log import decide_apply


def validate_request(args):
    """`plan_id` и `digest` — обязательные непустые строки."""
    data = args if isinstance(args, dict) else {}
    result = {}
    for name in ("plan_id", "digest"):
        value = data.get(name)
        if not isinstance(value, str) or not value.strip():
            raise AppError("invalid_input", "%s обязателен: строка" % name,
                           hint="Возьмите plan_id и digest из ответа `write_preview`")
        result[name] = value.strip()
    return result
