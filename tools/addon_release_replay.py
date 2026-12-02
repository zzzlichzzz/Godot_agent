"""Replay independent release-path cases, not a legacy parity claim."""
import json
from python.formats.addon_release import relative


def replay(folder):
    records = json.loads((folder / 'paths.json').read_text(encoding='utf-8'))
    count, failures = 0, []
    for label, expected in (('accepted', True), ('rejected', False)):
        for path in records[label]:
            count += 1
            try:
                actual = relative(path) == path
            except ValueError:
                actual = False
            if actual != expected:
                failures.append('release path: ' + path)
    return count, count - len(failures), failures
