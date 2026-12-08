"""Animation supplies codecs/batches to the unchanged shared history/replay policy."""
from python.modules.graphics.shared.history import Session as History, restore as restore_history
from .domain.document import validate
from .domain.operations import apply_batch
from .serialization import canonical


class Session(History):
    validate = staticmethod(validate)
    apply_batch = staticmethod(apply_batch)
    canonical = staticmethod(canonical)


def restore(checkpoint):
    return restore_history(checkpoint, Session)
