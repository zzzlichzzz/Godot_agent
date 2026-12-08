"""Internal pure core port; durable workspace authority is a separate boundary."""
from .domain.document import fail, ident, integer, keys, new_document, validate
from .serialization import _canonical_validated, canonical, parse
from .domain.mesh import diagnostics, transformed
from .domain.operations import apply_batch
from .domain.query import read, world_matrices, placements, frame
from .domain.affine import compose, invert
from .export import export_spec
from .scope import context, check_scope, diagnostic_feedback


class ModelingCore:
    """One implementation used by human actions, proposals and export preparation."""
    schema_version = 1
    new = staticmethod(new_document)
    validate = staticmethod(validate)
    model_error = staticmethod(fail)
    validate_identifier = staticmethod(ident)
    validate_integer = staticmethod(integer)
    require_keys = staticmethod(keys)
    serialize = staticmethod(canonical)
    serialize_owned = staticmethod(_canonical_validated)
    parse = staticmethod(parse)
    transition = staticmethod(apply_batch)
    read = staticmethod(read)
    placements = staticmethod(placements)
    export_spec = staticmethod(export_spec)
    context = staticmethod(context)
    check_scope = staticmethod(check_scope)
    diagnostic_feedback = staticmethod(diagnostic_feedback)

    @staticmethod
    def apply(document, operations, request_id):
        document, receipt = apply_batch(document, operations, request_id)
        canonical(document)  # byte budget before returning a publishable result
        return document, receipt

    @staticmethod
    def diagnose(document):
        document = validate(document)
        return diagnostics(document, world_matrices(document))

    @staticmethod
    def meshes(document, ids, relative_to='world'):
        """Explicit addressed display data, never an implicit provider context."""
        document = validate(document)
        # Reuse the addressed reader to validate IDs and enforce page budgets.
        selected = read(document, 'elements', ids=ids, fields=['id'], limit=100)
        if selected['next_offset'] is not None:
            from .domain.document import fail
            fail('Read at most 100 meshes per page.')
        wanted = {row['id'] for row in selected['items']}
        worlds = world_matrices(document)
        inverse_frame = invert(frame(document, relative_to, worlds))
        materials = {row['id']:row for row in document['materials']}
        result = []
        for element in document['elements']:
            if element['id'] not in wanted or element['type'] == 'group':
                continue
            mesh = transformed(element, compose(inverse_frame, worlds[element['id']]),
                               materials[element['material']].get('texture') if element['material'] else None,
                               worlds[element['id']])
            row = dict(id=element['id'], material=element['material'], **mesh)
            if element['type'] == 'mesh':
                for surface in row['surfaces']:
                    surface['material_data'] = materials[surface['material']]
            result.append(row)
        return dict(revision=document['revision'], meshes=result)


def build_core(_read_files):
    """No filesystem access, background tasks, or project effects at activation."""
    return ModelingCore()
