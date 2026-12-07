"""Editor-domain compatibility facade for pure overlap analysis."""
from python.modules.modeling.shared import surface_conflicts as _analysis

MAX_TRIANGLE_PAIR_CHECKS = _analysis.MAX_TRIANGLE_PAIR_CHECKS
MAX_SURFACE_ISSUES = _analysis.MAX_SURFACE_ISSUES


def find(parts):
    return _analysis.find(parts, MAX_TRIANGLE_PAIR_CHECKS, MAX_SURFACE_ISSUES)
