"""Resolve and enumerate through the existing project-text filesystem port."""
from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel
from python.kernel.schema import validate
from .domain import core
from ..shared.extensions import normalize_only_exts
from .tools import TREE

ARGS = {"type": "object", "properties": {
    "subdir": {"type": "string"}, "max_depth": {"type": "integer", "minimum": 0, "maximum": 64},
    "max_entries": {"type": "integer", "minimum": 0, "maximum": 200000},
    "only_exts": {"type": ["array", "null"], "items": {"type": "string"}}}, "additionalProperties": False}


def build(args, ctx):
    problems = validate(args, ARGS)
    if problems:
        raise AppError("invalid_input", "; ".join(problems))
    return _build(args, ctx)


def call(tool, args, ctx):
    if tool != "tree":
        raise AppError("unknown_tool", "project_text.tree only owns tree")
    problems = validate(args, TREE.args)
    if problems:
        raise AppError("invalid_input", "; ".join(problems))
    return _build(args, ctx, public=True)


def _project_dir(value):
    # A real directory named res is addressed as res/foo or res://res/foo.
    suffix = value[6:] if value.startswith('res://') else value.removeprefix('res//')
    suffix = suffix.replace('\\', '/')
    if suffix in ('', '.', './'):
        return 'res://'
    if '..' in suffix.split('/'):
        raise AppError('denied', 'Путь вне проекта отклонен: ' + value)
    rel = normalize_rel(suffix)
    if rel is None or ':' in rel:
        raise AppError('invalid_input', 'Укажите каталог внутри проекта, например scripts/player/ или res://scripts/player/')
    return 'res://' + rel


def _build(args, ctx, *, public=False):
    fs = ctx.port("project_text_fs")
    path = args.get("subdir") or "res://"
    if public:
        path = _project_dir(path)
    depth = args.get("max_depth", 3 if public else 8)
    try:
        base = fs.resolve(path, ctx.path_policy, tree=True)
    except AppError as exc:
        if not public and exc.kind == "denied" and "политикой доступа" in exc.message:
            return core.build([], path[6:].rstrip("/"))
        raise
    if not fs.is_dir(base):
        raise AppError("not_found", "Папка не найдена: " + path)
    try:
        visible = (lambda row, rel: core.visible_at_depth(row, rel, depth)) if public else core.visible_entry
        if public:
            entries, scan_truncated = fs.entries(base, ctx.path_policy, visible,
                                                  max_scanned=TREE.limits['max_scanned'])
        else:
            entries = fs.entries(base, ctx.path_policy, visible)
    except OSError:
        raise AppError("denied", "Папка недоступна для чтения: " + path) from None
    extensions = args.get("only_exts")
    if public:
        extensions = normalize_only_exts(extensions)
    result = core.build(entries, base, depth, args.get("max_entries", 200), extensions,
                        max_nodes=TREE.limits["max_nodes"] if public else None)
    if public:
        result['truncated'] |= scan_truncated
    return result
