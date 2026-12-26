"""Public ask orchestration: validate through the pure domain, call the port."""
from functools import partial

from python.kernel.errors import AppError

from .domain import core, evidence, references, terms


def call(tool, args, ctx):
    if tool != "ask":
        raise AppError("unknown_tool", "context.ask отвечает только за ask")
    request = core.build_request(args, ctx.path_policy)
    if request['target'] is None:
        intent = terms.intent(request['query'])
        if intent:
            request['lookup'] = partial(evidence.describe, intent, request['budget_chars'])
    port = ctx.port('librarian')
    if getattr(port, 'supports_csharp', False):
        target = references.target(request['query'])
        if target:
            request['reference'] = partial(references.describe, target, request['budget_chars'])
            if target.path:
                request['file_match'] = target.matches
    return port.answer(**request)
