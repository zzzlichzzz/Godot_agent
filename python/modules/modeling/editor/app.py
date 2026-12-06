"""Internal pure core port; durable workspace authority is a separate boundary."""
from .domain.document import new_document, validate
from .serialization import canonical, parse
from .domain.mesh import diagnostics, transformed
from .domain.operations import apply_batch
from .domain.query import read, world_matrices, placements, frame
from .domain.affine import compose, invert
from .session import Session
from .checkpoint import checkpoint, restore, reopen
from .export import export_spec
from .scope import context, check_scope, diagnostic_feedback


class ModelingCore:
    """One implementation used by human actions, proposals and export preparation."""
    schema_version = 1
    new = staticmethod(new_document)
    validate = staticmethod(validate)
    serialize = staticmethod(canonical)
    parse = staticmethod(parse)
    read = staticmethod(read)
    placements = staticmethod(placements)
    session = staticmethod(Session)
    checkpoint = staticmethod(checkpoint)
    restore = staticmethod(restore)
    reopen = staticmethod(reopen)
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
        return dict(revision=document['revision'], meshes=[dict(
                    id=e['id'], material=e['material'],
                    **transformed(e, compose(inverse_frame, worlds[e['id']]),
                                  _uv_mode(materials.get(e['material'])), worlds[e['id']]))
                    for e in document['elements']
                    if e['id'] in wanted and e['type'] != 'group'])


def _uv_mode(material):
    binding = material.get('texture') if isinstance(material, dict) else None
    return binding.get('uv_mode', 'legacy') if isinstance(binding, dict) else 'legacy'


def build_core(_read_files):
    """No filesystem access, background tasks, or project effects at activation."""
    return ModelingCore()
