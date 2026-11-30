"""Bounded names only; never infer arguments, write operations or permission."""
from functools import lru_cache

from .read_actions import READ_ACTIONS


ALIASES = {'read_file_content': 'read_file', 'read_files_content': 'read_file'}


def _one_edit(left, right):
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        different = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
        return len(different) == 1 or (len(different) == 2
            and different[1] == different[0] + 1
            and left[different[0]] == right[different[1]]
            and left[different[1]] == right[different[0]])
    short, long = sorted((left, right), key=len)
    i = 0
    while i < len(short) and short[i] == long[i]:
        i += 1
    return short[i:] == long[i + 1:]


@lru_cache(maxsize=128)
def _similar(name):
    normalized = name.strip().lower().replace('-', '_').replace(' ', '_')
    if normalized in READ_ACTIONS:
        return normalized
    if normalized in ALIASES:
        return ALIASES[normalized]
    matches = [candidate for candidate in READ_ACTIONS if _one_edit(normalized, candidate)]
    return matches[0] if len(matches) == 1 else None


def canonical_read_name(name):
    if not isinstance(name, str):
        return None
    if name in READ_ACTIONS:
        return name  # The common path never performs similarity search or caches inputs.
    if (not 1 <= len(name) <= 64 or not name.isascii()
            or any(not (c.isalnum() or c in '_- ') for c in name)):
        return None
    return _similar(name)
