"""modules/editing/shared/plan_log.py - чтение WAL плана (ADR-0005).

Обе механики воронки читают одни и те же записи (`PREPARED`, `APPLYING`,
`RECEIPT`, `COMMITTED`, `RESTORED`, `ROLLED_BACK`). Дублировать разбор нельзя:
разошедшееся чтение означает, что откат не видит квитанций применения.
Функции чистые: записи приходят списком, время — аргументом.
"""

from python.kernel.write_plan import CONFIRM_TTL, STATES
from python.kernel.errors import AppError


def state_of(entries):
    """Состояние плана: последняя запись из `STATES`.

    `RECEIPT` и `RESTORED` — учётные записи, а не состояния плана: если их
    считать, recovery увидит «RECEIPT» вместо `APPLYING` и ничего не откатит.
    """
    for record in reversed(list(entries or ())):
        state = record.get("state")
        if state in STATES:
            return str(state)
    return ""


def plan_of(entries):
    """План из записи `PREPARED`; без неё плана нет."""
    for record in entries or ():
        plan = record.get("plan")
        if record.get("state") == "PREPARED" and isinstance(plan, dict):
            return plan
    return None


def entry_id_of(plan_id, index):
    """`"<plan_id>#<n>"` — формат зафиксирован ADR-0005 и не меняется."""
    return "%s#%d" % (plan_id, int(index))


def next_index(entries):
    """Номер следующего `APPLYING`: 1 для первого применения."""
    return 1 + sum(1 for record in entries or ()
                   if record.get("state") == "APPLYING")


def receipts_of(entries, entry_id):
    """Квитанции одного применения по порядку шагов."""
    return [dict(record["receipt"]) for record in entries or ()
            if record.get("state") == "RECEIPT"
            and record.get("entry_id") == entry_id
            and isinstance(record.get("receipt"), dict)]


def restored_of(entries, entry_id):
    """Paths already restored for this entry, for manual retry and recovery."""
    return {record.get("path") for record in entries or ()
            if record.get("state") == "RESTORED" and record.get("entry_id") == entry_id}


def committed_entry(entries):
    """Запись `COMMITTED`: идемпотентный повтор возвращает её результат."""
    for record in reversed(list(entries or ())):
        if record.get("state") == "COMMITTED":
            return record
    return None


def is_expired(created_at, now, ttl=CONFIRM_TTL):
    """План старше `confirm_ttl` секунд применять нельзя (ADR-0005)."""
    return bool(created_at) and float(now) - float(created_at) > float(ttl)


def decide_apply(entries, digest, created_at, now, ttl=CONFIRM_TTL):
    """Common pure WAL decision, formerly editing.write_apply.domain.core."""
    plan = plan_of(entries)
    if plan is None:
        raise AppError("not_found", "план не найден",
                       hint="Постройте план заново (`write_preview`)")
    state = state_of(entries)
    if plan.get("digest") != digest:
        raise AppError("stale_plan", "digest не совпадает с планом",
                       details={"expected": plan.get("digest"), "got": digest},
                       hint="Подтверждайте ровно тот план, который показан")
    if state == "COMMITTED":
        record = committed_entry(entries)
        if record is None or not isinstance(record.get("result"), dict):
            raise AppError("internal", "COMMITTED без результата")
        return {"reuse": record}
    if state in ("ROLLING_BACK", "ROLLED_BACK"):
        raise AppError("conflict", "план уже откатывается или откачен",
                       details={"reason": "already_rolled_back", "state": state})
    if state == "APPLYING":
        raise AppError("conflict", "план уже применяется",
                       details={"reason": "plan_state:%s" % state})
    if state == "EXPIRED":
        raise AppError("not_found", "срок подтверждения истёк",
                       details={"state": state}, hint="Постройте план заново")
    if is_expired(created_at, now, ttl):
        raise AppError("not_found", "срок подтверждения истёк",
                       details={"state": "EXPIRED", "ttl": int(ttl)},
                       hint="Постройте план заново (`write_preview`)")
    return {"plan": plan}
