"""One internal publication owner, shared independently of modeling UI."""
from python.kernel.module_spec import ModuleSpec
from .service import build_publication

MODULE = ModuleSpec(id='publication.files',version='0.1.0',
    requires=('editing.write_apply',),requires_ports=('file_plan_funnel',),
    internal_services=('publication.files',),port_factories={'file_publication':build_publication},
    corpus='corpus')
