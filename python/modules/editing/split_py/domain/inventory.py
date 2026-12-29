"""Python split inventory API for existing planning callers."""
from python.formats.python_inventory import (
    SplitError, _expand_comments, _import_bindings, _other_item, _segment_text, _used_names,
    decode, file_inventory,
)
