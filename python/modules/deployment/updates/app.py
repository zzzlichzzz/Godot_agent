"""Public internal service facade; installer operations remain in this owner."""
from .domain import digest, version
from .operations import apply, rollback


def is_newer(candidate, current):
    return version(candidate) > version(current)


def prepare(store, archive, sha256, platform):
    store.validate()
    release = store.stage(archive, sha256, platform)
    rows = []
    for item in release['files']:
        before = store.identity(item['path'])
        after = {'sha256': item['sha256'], 'mode': item['mode'], 'size': item['size']}
        if before != after:
            store.backup(item['path'])
            rows.append({'path': item['path'], 'before': before, 'after': after})
    plan = {'schema': 1, 'version': release['version'], 'files': rows}
    store.save('plan.json', plan)
    return {'plan': plan, 'digest': digest(plan)}
