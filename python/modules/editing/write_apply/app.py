"""modules/editing/write_apply/app.py - применение плана под локом (ADR-0005).

Только оркестрация (≤ 80 строк): лок → проверки домена → на каждый шаг «бэкап,
правка, квитанция» → `COMMITTED`. Сбой шага откатывает уже применённое и
пробрасывает исходную ошибку: проект остаётся как до `apply` (ADR-0005).
"""

import time

from python.kernel.errors import AppError
from python.kernel.approval import require_explicit_confirmation
from python.kernel.csharp_transfer import (rename_analysis_fingerprint,
    require_safe_rename_analysis, symbol_rename_queries)
from python.modules.editing.shared import funnel, plan_log

from . import report
from .domain import core

TOOL = "write_apply"

def call(tool, args, ctx):
    """Применить `PREPARED`-план: повтор с тем же digest эффекта не даёт."""
    if tool != TOOL:
        raise AppError("unknown_tool", "модуль editing.write_apply не владеет %r"
                       % (tool,), hint="Список инструментов даёт tools/list")
    request = core.validate_request(args)
    lock = ctx.port("lock")
    if not lock.acquire():
        raise AppError("conflict", "проект занят другой записью",
                       details={"reason": "lock_busy"},
                       hint="Дождитесь завершения другого apply")
    try:
        return _apply(ctx, request)
    finally:
        lock.release()

def _apply(ctx, request):
    journal = ctx.port("journal")
    plan_id = request["plan_id"]
    entries = journal.read(plan_id)
    require_explicit_confirmation(entries, ctx.path_policy)
    created = journal.modified_at(plan_id) if entries else 0.0
    decision = core.decide_apply(entries, request["digest"], created, time.time())
    if "reuse" in decision:
        if any(step["op"] in ("move", "replace_raw", "dir_case")
               for step in plan_log.plan_of(entries)["steps"]):
            raise AppError("stale_plan", "план переноса уже применён")
        return decision["reuse"]["result"]
    _recheck_symbol_bindings(ctx, entries)
    return funnel.execute(ctx, decision["plan"], report.result)


def _recheck_symbol_bindings(ctx, entries):
    prepared = next((row for row in entries if row.get('state') == 'PREPARED'), None)
    if not prepared:
        return
    detail = prepared.get('detail') or {}
    action = detail.get('action')
    queries = list(symbol_rename_queries(action))
    if detail.get('tool') == 'write_preview' and not queries:
        raise AppError('stale_plan', 'Предпросмотр не содержит исходный запрос переименования; постройте новый план.')
    if not queries:
        return
    checks = detail.get('rename_checks')
    if (not isinstance(checks, list) or len(checks) != len(queries) or
            any(row.get('query') != query or not row.get('fingerprint')
                for row, query in zip(checks, queries))):
        raise AppError('stale_plan', 'План переименования не содержит проверяемый отпечаток связей.')
    for row in checks:
        try:
            analysis = ctx.call_tool('analyze_rename', row['query'])
        except AppError as exc:
            raise AppError('stale_plan', 'Связи переименования больше нельзя проверить; постройте новый план.') from exc
        require_safe_rename_analysis(analysis, stale=True)
        if rename_analysis_fingerprint(analysis) != row['fingerprint']:
            raise AppError('stale_plan', 'Связи переименования изменились после предпросмотра.')

