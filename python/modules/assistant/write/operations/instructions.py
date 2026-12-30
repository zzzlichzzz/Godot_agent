"""Editor-only fixed proposal. Never accept a path, template or tool call from the client."""
import hashlib
import re

from python.formats.mcp_instructions import BLOCKS, REVISION, proposal
from python.kernel import wal_log
from python.kernel.approval import policy_snapshot, require_explicit_confirmation
from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from ..domain.core import compile_plan, require_owned
from .stage import stage_deltas

TARGET = 'res://AGENTS.md'
_ORIGINAL = hashlib.sha256(BLOCKS[0].encode()).hexdigest()


def _delta(before, change):
    if change.state != 'PREPARED':
        raise AppError('denied', 'План инструкций изменён.')
    after = change.after
    if len(after) > READ_TEXT_MAX_BYTES:
        raise AppError('invalid_input', 'AGENTS.md превышает лимит текста.')
    return dict(path=TARGET, before_bytes=before, after_bytes=after)


def _action(claude, revision):
    action = dict(action='mcp_project_instructions', path=TARGET, claude=claude)
    if revision != _ORIGINAL:
        action['revision'] = revision
    return action


def owned(ctx, plan_id, entries):
    """Recompile the single fixed delta before accepting stored plans or recovery."""
    record = require_owned(entries)
    detail = record['detail']
    action = detail.get('action', {})
    revision = action.get('revision', _ORIGINAL)
    policy = policy_snapshot(ctx.path_policy)
    if (detail.get('requires_confirmation') is not True or detail.get('policy') != policy
            or not isinstance(action.get('claude'), bool) or action != _action(action['claude'], revision)
            or not isinstance(revision, str) or 'package' in detail):
        raise AppError('denied', 'Другой проект или операция.')
    original = detail['diffs'][0]['before']
    before = None if original is None else original.encode('utf-8')
    change = proposal(before, revision)
    delta = _delta(before, change)
    plan, diffs = compile_plan([delta], action, policy, plan_id)
    if record['plan'] != plan.as_dict() or diffs != detail['diffs']:
        raise AppError('denied', 'План инструкций изменён.')
    post = hashlib.sha256(delta['after_bytes']).hexdigest()
    entry = wal_log.entry_id_of(plan_id, 1)
    for row in entries:
        if row['state'] in ('APPLYING', 'EFFECT_INTENT', 'RECEIPT', 'COMMITTED', 'ROLLING_BACK', 'RESTORED'):
            if row.get('entry_id') != entry:
                raise AppError('denied', 'Другая запись применения инструкций.')
        if row['state'] in ('EFFECT_INTENT', 'RECEIPT'):
            receipt = row['receipt'] if row['state'] == 'RECEIPT' else row
            field = 'step_id' if row['state'] == 'RECEIPT' else 'target'
            if (receipt.get(field) != TARGET or receipt.get('applied_hash') != post
                    or receipt.get('undo_token') != ('' if before is None else plan_id + '/1.bin')):
                raise AppError('denied', 'Чужая квитанция инструкций.')
    if wal_log.committed_entry(entries) and len(wal_log.receipts_of(entries, entry)) != 1:
        raise AppError('denied', 'Нет единственной квитанции инструкций.')
    return plan, delta, action, change


def _preview(ctx, before, claude, automatic):
    change = proposal(before)
    if automatic and not change.previous and ctx.port('previously_seen')():
        return dict(state='SEEN')
    if change.state != 'PREPARED':
        result = dict(state=change.state)
        if change.state == 'INSTALLED':
            journal = ctx.port('journal')
            for key in sorted(journal.plan_ids(), key=journal.modified_at, reverse=True):
                entries = journal.read(key)
                if wal_log.state_of(entries) != 'COMMITTED':
                    continue
                plan, delta, _, applied = owned(ctx, key, entries)
                if delta['after_bytes'] == before:
                    require_explicit_confirmation(entries, ctx.path_policy)
                    result.update(plan_id=key, digest=plan.digest, create=delta['before_bytes'] is None,
                                  update=bool(applied.previous))
                    break
        return result
    prepared = stage_deltas(_action(claude, REVISION), ctx, {'files': [_delta(before, change)]})
    return dict(state=change.state, plan_id=prepared['plan_id'], digest=prepared['digest'],
                create=before is None, claude=claude, addition=change.addition, previous=change.previous)


def run_locked(ctx, recover, command, plan_id, digest, approved):
    """Restrict this private journal to confirmed, recompiled AGENTS.md effects."""
    if command not in ('offer', 'preview', 'apply', 'decline', 'rollback'):
        raise AppError('invalid_input', 'Неизвестная команда инструкций.')
    journal = ctx.port('journal')
    for pending in journal.plan_ids():
        entries = journal.read(pending)
        if wal_log.state_of(entries) in ('APPLYING', 'ROLLING_BACK'):
            owned(ctx, pending, entries)
            require_explicit_confirmation(entries, ctx.path_policy)
            ctx.port('instruction_input')()
    if any(item['action'] in ('failed', 'lock_busy') for item in recover()):
        raise AppError('conflict', 'Не завершено восстановление AGENTS.md.')
    result = execute(ctx, command, plan_id, digest, approved)
    if result['state'] in ('SEEN', 'INSTALLED', 'CUSTOM', 'REJECTED', 'ROLLED_BACK', 'COMMITTED'):
        ctx.port('mark_seen')()
    return result


def execute(ctx, command, plan_id, digest, approved):
    if command in ('apply', 'rollback') and approved is not True:
        raise AppError('denied', 'Нужно явное подтверждение.')
    if command in ('preview', 'offer'):
        if plan_id or digest or approved:
            raise AppError('invalid_input', 'Неожиданные параметры предпросмотра.')
        lock = ctx.port('lock')
        if not lock.acquire():
            raise AppError('conflict', 'Проект занят.')
        try:
            before, claude = ctx.port('instruction_input')()
            return _preview(ctx, before, claude, command == 'offer')
        finally:
            lock.release()
    if command not in ('apply', 'decline', 'rollback') or not re.fullmatch('plan_[0-9a-f]{12}', plan_id):
        raise AppError('invalid_input', 'Нужен план инструкций.')
    entries = ctx.port('journal').read(plan_id)
    plan, delta, action, _ = owned(ctx, plan_id, entries)
    if digest != plan.digest:
        raise AppError('stale_plan', 'Другой digest.')
    if command == 'rollback':
        receipt = wal_log.committed_entry(entries)
        if (not receipt or wal_log.state_of(entries) != 'COMMITTED'
                or ctx.port('instruction_input')()[0] != delta['after_bytes']):
            raise AppError('conflict', 'Нет подходящей записи или файл изменён.')
        result = ctx.call_tool('assistant_rollback', dict(plan_id=plan_id, entry_id=receipt['entry_id']))
    else:
        if action.get('revision') != REVISION:
            raise AppError('stale_plan', 'Обновился шаблон инструкций. Откройте предпросмотр заново.')
        if command == 'apply' and ctx.port('instruction_input')() != (delta['before_bytes'], action['claude']):
            raise AppError('stale_plan', 'Файлы правил изменились.')
        result = ctx.call_tool('assistant_confirm', dict(plan_id=plan_id, digest=digest, approved=command == 'apply'))
    return dict(state=result['state'])
