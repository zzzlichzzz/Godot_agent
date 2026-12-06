"""Public pure service. A qualified report is conditional, not render evidence."""
from .domain import qualify
from .repair import propose


class ModelSafety:
    def qualify(self, core, document, motions=None, profile='godot463_compatibility_v1', budgets=None):
        return qualify(core, document, motions, profile, budgets)

    def propose_repair(self, core, document, report, selected, reference, finding_index=0):
        return propose(core, document, report, selected, reference, finding_index)
