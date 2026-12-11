"""One guarded owner for addon installation; all IO through its store port."""
from .domain import digest


def checked(store, expected):
    store.validate()
    plan = store.load('plan.json')
    if digest(plan) != expected:
        raise ValueError('Plan digest mismatch')
    return plan


def apply(store, expected, approved=False):
    if approved is not True:
        raise ValueError('Explicit approval required')
    with store.lock():
        plan = checked(store, expected)
        if store.load('journal.json') is not None:
            raise ValueError('Plan already started; use recovery/rollback')
        for row in plan['files']:
            if store.identity(row['path']) != row['before'] or store.staged_identity(row['path']) != row['after']:
                raise ValueError('Stale deployment or stage')
        store.preflight(row['path'] for row in plan['files'])
        journal = {'state': 'applying', 'completed': [], 'pending': None, 'digest': expected}
        store.save('journal.json', journal)  # Durable intent before first effect.
        try:
            for row in plan['files']:
                if store.identity(row['path']) != row['before'] or store.staged_identity(row['path']) != row['after']:
                    raise ValueError('Deployment changed during installation')
                journal['pending'] = row['path']
                store.save('journal.json', journal)
                store.replace(row['path'])
                if store.identity(row['path']) != row['after']:
                    raise ValueError('Installed identity mismatch')
                journal['completed'].append(row['path'])
                journal['pending'] = None
                store.save('journal.json', journal)
            journal['state'] = 'committed'
            store.save('journal.json', journal)
        except Exception:
            _restore(store, plan, journal)
            raise
    return {'ok': True, 'version': plan['version'], 'updated_files': len(plan['files'])}


def _restore(store, plan, journal):
    affected = set(journal['completed']) | {journal.get('pending')}
    rows = [row for row in plan['files'] if row['path'] in affected]
    # Full conflict preflight, including a step interrupted before its receipt.
    for row in rows:
        if store.identity(row['path']) not in (row['before'], row['after']):
            journal['state'] = 'recovery_required'
            store.save('journal.json', journal)
            raise ValueError('Rollback conflict: preserve foreign changes')
    for row in reversed(rows):
        if store.identity(row['path']) != row['before']:
            store.restore(row['path'], row['before'])
        journal['completed'] = [p for p in journal['completed'] if p != row['path']]
        if journal['pending'] == row['path']:
            journal['pending'] = None
        store.save('journal.json', journal)
    journal['state'] = 'rolled_back'
    store.save('journal.json', journal)


def rollback(store, expected, approved=False):
    if approved is not True:
        raise ValueError('Explicit approval required')
    with store.lock():
        plan = checked(store, expected)
        journal = store.load('journal.json')
        if not journal or journal['digest'] != expected or journal['state'] == 'rolled_back':
            raise ValueError('No recoverable installation')
        store.preflight(row['path'] for row in plan['files'])
        _restore(store, plan, journal)
    return {'ok': True, 'state': 'rolled_back'}
