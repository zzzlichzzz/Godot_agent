"""One read-only admission check for panel preview and locked COMMITTED rollback."""
from python.kernel.csharp_transfer import rollback_proof, verified_transfer
from python.kernel.errors import AppError
from . import funnel, script_edits


def guard(ctx, plan, step):
    rel = script_edits.rel_of(step['target'])
    if step['op'] in ('move', 'dir_case'):
        funnel.guard_transfer(ctx, rel, script_edits.rel_of(step['payload']['dest']),
                              check_csharp=not verified_transfer(plan, step))
    else:
        funnel.guard_path(ctx, rel)


def _directories(writer, steps, receipts):
    """Refuse a replaced directory or a foreign child before removing anything."""
    children = {}
    for step in steps:
        if step['op'] in ('mkdir', 'create', 'move'):
            path = step['payload']['dest'] if step['op'] == 'move' else step['target']
            parent, _, name = path.rpartition('/')
            children.setdefault(parent, set()).add(name)
    for step, receipt in zip(steps, receipts):
        if step['op'] != 'mkdir':
            continue
        target, proof = step['target'], receipt['applied_hash']
        rel = script_edits.rel_of(target)
        if (not proof or proof != receipt['undo_token'] or writer.actual_rel(rel) != rel
                or not writer.directory_contains_only(rel, proof, children.get(target, set()))):
            raise AppError('conflict', 'Каталог изменился после применения: ' + target,
                           details={'path': target, 'reason': 'directory_changed'},
                           hint='Откат не начат. Проверьте каталог на подмену и посторонние файлы (например, .gd.uid).')


def preflight(ctx, plan, receipts, entries, entry_id):
    """Receipts arrive in apply order. Never simulate a partial committed plan."""
    try:
        steps = plan['steps']
        targets = [s['target'] for s in steps]
        if (not targets or len(set(targets)) != len(targets)
                or targets != [r['step_id'] for r in receipts]):
            raise ValueError('incomplete receipts')
        for step, receipt in zip(steps, receipts):
            if step['op'] not in ('move', 'dir_case', 'mkdir', 'create', 'delete', 'replace_raw', 'script_edit'):
                raise ValueError('unknown inverse')
            if (not isinstance(receipt['applied_hash'], str) or not isinstance(receipt['undo_token'], str)
                    or bool(receipt['applied_hash']) != (step['op'] not in ('dir_case', 'delete'))):
                raise ValueError('incomplete receipt')
            guard(ctx, plan, step)
        writer = ctx.port('writer')
        if proof := rollback_proof(plan, receipts):
            writer.check_csharp_sources(proof, ctx.path_policy, rollback=True)
        _directories(writer, steps, receipts)
        shadow = {}
        for step, receipt in zip(reversed(steps), reversed(receipts)):
            target = step['target']
            if step['op'] == 'dir_case':
                dest = script_edits.rel_of(step['payload']['dest'])
                if writer.actual_rel(dest) != dest:
                    raise AppError('conflict', 'Изменён регистр каталога: ' + target, details={'path': target})
            funnel.check_inverse(writer, ctx.port('backups'), plan, step, receipt.get('undo_token', ''),
                                 receipt['applied_hash'], entries, entry_id, shadow)
            # A move may be followed by an edit to the destination. The move
            # sees bytes restored by that inverse, not the final edited file.
            if step['op'] == 'move':
                shadow[step['payload']['dest']] = ''
            shadow[target] = funnel.restore_expected(plan, target)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AppError('conflict', 'Не удалось подтвердить все шаги отката.',
                       details={'reason': 'post_state_mismatch'}) from exc
