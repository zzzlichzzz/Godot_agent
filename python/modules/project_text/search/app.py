"""Validate and dispatch text search through the file system port."""

from python.kernel.errors import AppError
from python.kernel.paths import normalize_rel
from .domain import core
from .scan import search
from .settings import SEARCH_MAX_CONTEXT_LINES, SEARCH_MAX_RESULTS

TOOL = "search"


def call(tool, args, ctx):
    """Обработчик инструмента `search` для этого модуля."""
    if tool != TOOL:
        raise AppError("unknown_tool", "модуль project_text.search не владеет %r" % (tool,),
                       hint="Список инструментов даёт tools/list")
    query = core.build_query(
        args.get("query"),
        max_results=args.get("max_results", 30),
        context_lines=args.get("context_lines", 2),
        exclude_rel_prefixes=args.get("exclude_rel_prefixes") or (),
        case_insensitive=bool(args.get("case_insensitive", False)),
        agent_py_allowed=ctx.path_policy.agent_py_allowed,
        include_prefixes=_include_prefixes(args.get("include_rel_prefixes", ())),
        only_exts=args.get("only_exts"),
        snippet_chars=args.get("snippet_chars"),
    )
    _check_ranges(query)
    return search(ctx, query, args.get('offset'), metrics=args.get('metrics', False),
                  details=args.get('include_function', args.get('format') == 'compact'))


def _include_prefixes(values):
    roots = {'.', './', 'res://'}
    prefixes = []
    for value in set(values) - roots:
        rel = normalize_rel(value[6:] if value.startswith('res://') else value)
        if rel is None:
            raise AppError("invalid_input", "include_rel_prefixes must name project directories")
        prefixes.append(rel + '/')
    return () if roots.intersection(values) else tuple(prefixes)


def _check_ranges(query):
    if not 1 <= query.max_results <= SEARCH_MAX_RESULTS:
        raise AppError("invalid_input",
                       "max_results вне диапазона 1..%d" % SEARCH_MAX_RESULTS,
                       hint="Уменьшите квоту: большой поиск медленный и шумный")
    if not 0 <= query.context_lines <= SEARCH_MAX_CONTEXT_LINES:
        raise AppError("invalid_input",
                       "context_lines вне диапазона 0..%d" % SEARCH_MAX_CONTEXT_LINES,
                       hint="Контекст нужен для чтения, а не для обхода файла")
