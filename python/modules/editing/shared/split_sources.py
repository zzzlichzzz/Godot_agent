"""Read eligible files inside the nearest add-on, in native scan order."""
from python.formats.walk_order import native_walk_order
from python.kernel.errors import AppError


def addon_root(fs, rel):
    parent = rel.rsplit('/', 1)[0] if '/' in rel else ''
    while True:
        if fs.is_file((parent + '/' if parent else '') + 'plugin.cfg'):
            return parent
        if not parent:
            raise AppError('invalid_input', 'донор не находится внутри аддона с plugin.cfg')
        parent = parent.rsplit('/', 1)[0] if '/' in parent else ''


def sources(fs, paths, prefix, policy, donor, donor_raw, eligible):
    for path in native_walk_order(paths):
        if not path.startswith(prefix):
            continue
        rel = path[len(prefix):]
        if not eligible(rel) or policy.deny_reason(path):
            continue
        try:
            raw = donor_raw if rel == donor else fs.read_raw(path)
        except OSError:
            continue
        yield rel, raw
