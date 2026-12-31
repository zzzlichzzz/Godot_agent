"""Confirmed write loop; ordinary K1 chat remains read-only."""
from python.kernel.module_spec import ModuleSpec
from . import app
from .operations.instructions import run_locked
from .tools import TOOLS
MODULE=ModuleSpec(id='assistant.write',description='Нативный preview/confirm/apply/rollback.',
    provides_tools=tuple(t.name for t in TOOLS),requires_ports=('native_planner','journal','lock','chat_gateway','writer'),
    requires=('editing.write_apply','editing.rollback','assistant.judge','code_intel.usages'),
    internal_services=('project_instructions',), entrypoints={'call':app.call, 'project_instructions':run_locked})
