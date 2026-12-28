"""Select ordinary atomic preparation or a module-owned staged mixed proposal."""
from ..domain.core import validate_action
from ..domain.packages import split
from ..domain.request_shape import INPUT_HINT, transaction_shape
from .stage import _action, call as atomic
from .package import start


def call(args,ctx):
    action=_action(args)
    transaction_shape(action)
    action=validate_action(action)
    stages=split(action,ctx.path_policy)
    return atomic(args,ctx) if stages is None else start(stages,ctx)
