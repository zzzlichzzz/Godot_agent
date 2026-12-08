"""Static-art history uses the same bounded shared session implementation."""
from python.modules.graphics.shared.history import (HISTORY_LIMIT, HISTORY_BYTES, RECEIPTS,
    Session, restore, fingerprint, fail)
