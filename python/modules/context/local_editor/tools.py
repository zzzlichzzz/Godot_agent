from .app import LocalSection

TOOLS = ()
CONTRIBUTIONS = tuple(LocalSection(name) for name in ("editor", "runtime", "editor_metadata", "diagnostics"))
