"""Narrow, explicit context contributions for standalone local clients (ADR-0134)."""
from python.kernel.module_spec import ModuleSpec

MODULE = ModuleSpec(
    id="context.local_editor",
    description="Локальные секции editor, runtime, editor_metadata по запросу.",
    environment="cli",
    contributes_to=("context",),
    requires_ports=("local_editor",),
    capabilities=("context.local_editor",),
)
