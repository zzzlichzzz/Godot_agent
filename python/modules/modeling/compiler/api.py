"""Public pure compiler. Geometry is obtained only through the supplied core port."""
from .domain import selection, assemble, choices


class ModelCompiler:
    def choices(self, core, document):
        return choices(core.validate(document))

    def groups(self, core, document, merge_groups):
        return sorted(selection(core.validate(document), merge_groups))

    def compile(self, core, document, merge_groups=None):
        document = core.validate(document)
        core.serialize(document)  # Source budget before any mesh allocation.
        groups = selection(document, [] if merge_groups is None else merge_groups)
        spec = core.export_spec(document)
        if not groups:
            return spec
        meshes = {}
        for group, members in groups.items():
            ids = [row['id'] for row in members]
            meshes[group] = [row for offset in range(0, len(ids), 100)
                for row in core.meshes(document, ids[offset:offset+100], relative_to={'group':group})['meshes']]
        return assemble(spec, groups, meshes)
