"""Pure native architecture-map policies; decoded data, fresh index (B7)."""
from python.formats.architecture_map import (count_lines, core_dir_of, line_policy,
                                             load_map, name_checks_enabled, zone_for)
from python.formats.python_inventory import public_names

_SKIP_DIRS = {'__pycache__', 'dist', 'minilich_brain', 'parser_corpus',
              '.godot', 'agent_api_cache', '.git'}
def eligible(rel):
    return (rel.lower().endswith('.py') and
            not any(p in _SKIP_DIRS or p.startswith('.') for p in rel.split('/')[:-1]))


def name_index(sources):
    """Native sorted index from injected source bytes; no persistent snapshot."""
    index = {}
    for rel, raw in sorted(sources):
        if not eligible(rel):
            continue
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            continue
        names = public_names(text)
        if not names:
            continue
        for name, kind in names:
            index.setdefault(name, []).append((rel, kind))
    return index
