"""One exact top-level command contract; read-only discovery and safe refusals."""
from python.kernel.errors import AppError

COMMON = frozenset({'command', 'identity', 'draft_id', 'request_id'})
FIELDS = dict(draft_create={'plan'}, draft_read=set(), draft_diagnostics=set(),
              draft_preview={'query'}, draft_batch={'expected_revision', 'operations'},
              draft_advance={'expected_revision'}, draft_back={'expected_revision'},
              draft_offer={'expected_revision'}, draft_reject=set())
OPTIONAL = dict(draft_read={'query'}, draft_batch={'query'})


def command_fields():
    """Detached discovery, not authority or a full nested-operation JSON schema."""
    return {name:dict(required_fields=sorted(COMMON | fields),
                      revision_required='expected_revision' in fields,
                      optional_fields=sorted(OPTIONAL.get(name, set())))
            for name, fields in FIELDS.items()}


def validate(args):
    if not isinstance(args, dict) or not isinstance(args.get('command'), str) or args['command'] not in FIELDS:
        raise AppError('invalid_input', 'Use a known graphics AI command object.',
            hint='Load graphics_skill discover for command_fields; discovery grants no drawing authority.',
            details=dict(commands=sorted(FIELDS)))
    command = args['command']
    required = COMMON | FIELDS[command]
    optional = OPTIONAL.get(command, set())
    missing, extra = required-set(args), set(args)-required-optional
    if missing or extra:
        known = COMMON | set().union(*FIELDS.values())
        # Never echo arbitrary caller keys or values into an error/log.
        unexpected = sorted(key for key in extra if key in known)
        if extra-known:
            unexpected.append('<unrecognized>')
        raise AppError('invalid_input', 'Unknown/missing graphics AI command fields.',
            hint='Use required_fields and only documented optional_fields for this command, then retry with a fresh request_id. '
                 'graphics_skill discover lists command_fields. No drawing was applied.',
            details=dict(reason='graphics_command_fields', command=command,
                          required_fields=sorted(required), missing_fields=sorted(missing),
                          optional_fields=sorted(optional),
                          unexpected_fields=unexpected, unexpected_field_count=len(extra),
                          draft_unchanged=True))
    if command == 'draft_read' and 'query' in args:
        query = args['query']
        if not isinstance(query, dict) or set(query) != {'include_region_runs'} or type(query['include_region_runs']) is not bool:
            raise AppError('invalid_input', 'Invalid draft_read query.',
                hint='Omit query for the usual summary, or use query={"include_region_runs":true|false}. '
                     'Only the already approved draft recipient can request its private masks.',
                 details=dict(reason='graphics_read_query', draft_unchanged=True))
    if command == 'draft_batch' and 'query' in args:
        query = args['query']
        if (not isinstance(query, dict) or set(query) != {'editable_runs'}
                or not isinstance(query['editable_runs'], list) or not 1 <= len(query['editable_runs']) <= 256):
            raise AppError('invalid_input', 'Invalid draft_batch local query.',
                hint='Omit query for legacy behavior, or use query={"editable_runs":[[y,x0,x1],...]}, 1–256 inclusive in-bounds runs. It narrows this batch only and never expands permanent approval.',
                details=dict(reason='graphics_local_query', draft_unchanged=True))
