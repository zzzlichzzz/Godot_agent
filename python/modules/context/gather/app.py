"""Собирает `context` из своих секций и вкладов реестра (ADR-0004)."""

from python.kernel.errors import AppError
from python.modules.context.shared.context_section import is_unavailable, reason_of, unavailable

from .domain import core
from .architecture import project_brief

TOOL = "context"


def call(tool, args, ctx):
    """Обработчик единственного инструмента фичи."""
    if tool != TOOL:
        raise AppError("unknown_tool",
                       "context.gather: чужой инструмент %r" % (tool,),
                       hint="владелец `context` отвечает только за %r" % (TOOL,))
    registry = getattr(ctx, "registry", None)
    contributions = registry.contributions(TOOL) if registry is not None else ()
    if args.get("sections") is None:
        contributions = tuple(c for c in contributions if not getattr(c, "explicit_only", False))
    request = core.build_request(args, ctx.path_policy, contributions)
    target = {key: request[key] for key in ("path", "if_revision") if key in request}
    fragments, absent, sources = {}, [], {}
    for name in request["sections"]:
        contribution = core.find_contribution(contributions, name)
        brief = (name == 'architecture' and contribution is None
                 and registry is not None and registry.get('read') is not None)
        if args.get("include_sources"):
            sources[name] = core.source(name, contribution, brief)
        fragment = project_brief(ctx) if brief else _fragment(name, ctx, contribution, target)
        if is_unavailable(fragment):
            absent.append({"name": name, "reason": reason_of(fragment)})
        else:
            fragments[name] = fragment
    result = core.assemble(fragments, absent)
    if sources:
        result["sources"] = sources
    return result


def _fragment(name, ctx, contribution, target):
    """Фрагмент секции: встроенная — здесь, остальная — у вклада."""
    if name == "project":
        return _project(ctx)
    if name == "tools":
        return core.tools_section([(entry.spec.name, entry.spec.effects)
                                   for entry in ctx.registry.entries()])
    if contribution is None:
        return unavailable(core.NO_MODULE)
    try:
        fragment = contribution.fragment(target)
    except AppError as exc:
        if exc.kind not in ("engine_down", "unavailable", "not_found"):
            raise
        return unavailable(exc.kind)
    except Exception:  # вклад — чужой код: его сбой не валит весь вызов
        return unavailable("failed")
    return fragment if isinstance(fragment, dict) else unavailable("failed")


def _project(ctx):
    """Отсутствие project.godot и отказ чтения — разные результаты."""
    root = getattr(ctx.path_policy, "project_root", "")
    try:
        ctx.port("fs").read_text("project.godot")
    except FileNotFoundError:
        return core.project_section(root, None)
    except OSError:
        return unavailable("fs_unavailable")
    except AppError as exc:
        if exc.kind == "not_found":
            return core.project_section(root, None)
        if exc.kind not in ("unavailable", "engine_down"):
            raise
        return unavailable("fs_unavailable")
    return core.project_section(root, "res://project.godot")
