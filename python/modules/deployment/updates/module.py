"""Internal release installer, not a model-callable tool."""
from python.kernel.module_spec import ModuleSpec

MODULE = ModuleSpec(id='deployment.updates', internal_services=('addon_updates',))
