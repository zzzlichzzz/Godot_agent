"""Internal service only (ADR-0016): deliberately no public ToolSpec."""
from .ports import FilePreview

TOOLS = ()
CONTRIBUTIONS = (FilePreview(),)
