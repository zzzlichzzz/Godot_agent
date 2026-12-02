"""Closed, non-executable scaffold catalogue for this distribution (ADR-0107)."""
import ast
import os
from pathlib import Path
import re
import stat

MODULES_DIR = Path(__file__).resolve().parents[1] / 'modules'
PLANNED_MODULES = (
    'assistant.history', 'assistant.model_choice', 'assistant.routing',
    'code_intel.function_card', 'context.runtime_snapshot',
    'engine_kb.api_cache_refresh', 'engine_kb.engine_info',
    'project_ops.architecture', 'project_ops.settings_get', 'project_ops.settings_set',
    'verification.action_judge', 'verification.headless', 'verification.runtime_checks',
)


def _declared():
    if (not isinstance(PLANNED_MODULES, tuple) or
            any(not isinstance(name, str) or not re.fullmatch(r'[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*', name)
                for name in PLANNED_MODULES) or
            list(PLANNED_MODULES) != sorted(set(PLANNED_MODULES))):
        raise ValueError('invalid explicit planned-module catalogue')
    root = MODULES_DIR.absolute()
    return {root.joinpath(*name.split('.'), 'module.py'): name for name in PLANNED_MODULES}


def is_planned_path(path):
    return Path(path).absolute() in _declared()


def _plain(path):
    info = os.lstat(path)
    mount = getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', None)
    if stat.S_ISLNK(info.st_mode) or (mount is not None and getattr(info, 'st_reparse_tag', None) == mount):
        raise ValueError('planned scaffold contains a filesystem reference: %s' % path)
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValueError('planned scaffold contains a non-plain entry: %s' % path)
    return info


def _validate_scaffold(manifest):
    folder = manifest.parent
    for parent in (folder.parent.parent, folder.parent, folder):
        if not stat.S_ISDIR(_plain(parent).st_mode):
            raise ValueError('planned scaffold directory is missing: %s' % parent)
    if not stat.S_ISREG(_plain(manifest).st_mode):
        raise ValueError('planned scaffold module.py is not a file')
    pending = [folder]
    while pending:
        path = pending.pop()
        info = _plain(path)
        if stat.S_ISDIR(info.st_mode):
            pending.extend(child for child in sorted(path.iterdir(), reverse=True)
                           if child.name not in ('tests', '__pycache__'))
        elif path.suffix.lower() == '.py':
            tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
            if any(not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                        and isinstance(node.value.value, str)) for node in tree.body):
                raise ValueError('planned scaffold contains executable Python: %s' % path)


def inspect_plans(base):
    """Validate own-package plans without imports; other scan roots get no exemption."""
    if Path(base).absolute() != MODULES_DIR.absolute():
        return set(), []
    planned, failed = set(), []
    for manifest, name in _declared().items():
        try:
            _validate_scaffold(manifest)
        except Exception as exc:
            failed.append({'module': name, 'provides_tools': (),
                           'reason': '%s: %s' % (type(exc).__name__, exc)})
        else:
            planned.add(name)
    return planned, failed
