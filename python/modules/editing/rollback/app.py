"""Locked, receipt-based rollback: preflight, inverse effects, RESTORED (ADR-0005 §6.6)."""

from python.kernel.errors import AppError
from python.kernel.csharp_transfer import rollback_proof, verified_transfer
from python.modules.editing.shared import funnel, plan_log, script_edits

from . import report
from .domain import core

TOOL = "write_rollback"


def call(tool, args, ctx):
    """Вернуть байты квитанций: повтор уже откаченного — `conflict`."""
    if tool != TOOL:
        raise AppError("unknown_tool", "модуль editing.rollback не владеет %r"
                       % (tool,), hint="Список инструментов даёт tools/list")
    request = core.validate_request(args)
    lock = ctx.port("lock")
    if not lock.acquire():
        raise AppError("conflict", "проект занят другой записью",
                       details={"reason": "lock_busy"},
                       hint="Дождитесь завершения другой записи")
    try:
        return _rollback(ctx, request)
    finally:
        lock.release()


def _rollback(ctx, request):
    journal = ctx.port("journal")
    plan_id, entry_id = request["plan_id"], request["entry_id"]
    entries = journal.read(plan_id)
    state, receipts = core.check_can_rollback(entries, entry_id)
    plan = plan_log.plan_of(entries)
    if state == "COMMITTED":
        if proof := rollback_proof(plan, reversed(receipts)):
            ctx.port('writer').check_csharp_sources(proof, ctx.path_policy, rollback=True)
        funnel.preflight_rollback_directories(ctx, plan, receipts)
    if state != "ROLLING_BACK":
        journal.append(plan_id, {"state": "ROLLING_BACK", "entry_id": entry_id})
    done = plan_log.restored_of(entries, entry_id)
    restored = [_restore(ctx, plan, plan_id, entry_id, receipt, done) for receipt in receipts]
    directories = {step["target"] for step in plan["steps"] if step["op"] == "mkdir"}
    result = report.result(entry_id, plan_id, [row for row in restored if row["path"] not in directories])
    journal.append(plan_id, {"state": "ROLLED_BACK", "entry_id": entry_id,
                             "result": result})
    return result


def _restore(ctx, plan, plan_id, entry_id, receipt, done):
    """All operation-specific pre/post checks and inverses belong to the funnel."""
    target = receipt["step_id"]
    if target in done:
        return {"path": target, "hash": funnel.restore_expected(plan, target)}
    step = next(item for item in plan["steps"] if item["target"] == target)
    rel = script_edits.rel_of(target)
    if step["op"] in ("move", "dir_case"):
        funnel.guard_transfer(ctx, rel, script_edits.rel_of(step["payload"]["dest"]),
                              check_csharp=not verified_transfer(plan, step))
    else:
        funnel.guard_path(ctx, rel)
    writer = ctx.port("writer")
    if step["op"] != "mkdir" and funnel.intent_unstarted(writer, plan, target):
        return {"path": target, "hash": funnel.restore_expected(plan, target)}
    restored = funnel.restore(writer, ctx.port("backups"), plan, target,
                              receipt["undo_token"], receipt["applied_hash"],ctx.port("journal").read(plan_id),entry_id)
    ctx.port("journal").append(plan_id, {"state": "RESTORED", "entry_id": entry_id,
                                        "path": target, "hash": restored})
    return {"path": target, "hash": restored}
