"""D1/D4: one native public read tool; projected references, never a write plan."""
from python.kernel.tool_spec import ToolSpec

from python.kernel.read_limits import PATHS_FILE_BYTES as MAX_FILE_BYTES


def object_schema(properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


ARGS = object_schema({"old_path": {"type": "string"}, "new_path": {"type": "string"}})
ARGS['properties']['include_links'] = {'type': 'boolean', 'default': False}
REL_MATCH = {"type": "array", "minItems": 3, "maxItems": 3,
             "prefixItems": [{"type": "integer", "minimum": 0},
                             {"type": "integer", "minimum": 0}, {"type": "string"}],
             "items": {"type": ["integer", "string"]}}
FILE = object_schema({"path": {"type": "string"}, "occurrences": {"type": "integer", "minimum": 0},
                      "exact_matches": {"type": "integer", "minimum": 0},
                      "rel_matches": {"type": "array", "items": REL_MATCH}, "bom": {"type": "boolean"}})
RESULT = object_schema({"old_path": {"type": "string"}, "new_path": {"type": "string"},
                        "is_directory": {"type": "boolean"}, "file_count": {"type": "integer", "minimum": 0},
                        "reference_count": {"type": "integer", "minimum": 0},
                        "files": {"type": "array", "items": FILE}, "source_text": {"type": ["string", "null"]}})
PATH = {'type': 'string'}
LOCATION = {'path': PATH, 'line': {'type': 'integer', 'minimum': 1}}
REASON = {'type': 'string', 'enum': ['too_large', 'unreadable', 'invalid_utf8', 'parser_unavailable',
                                   'incomplete_source', 'ambiguous_uid', 'invalid_uid']}
RESULT['properties']['links'] = object_schema({
    'changed_paths': {'type': 'array', 'items': PATH},
    'uid_references': {'type': 'array', 'items': object_schema(dict(LOCATION, uid=PATH))},
    'dynamic': {'type': 'array', 'items': object_schema(LOCATION)},
    'unavailable': {'type': 'array', 'items': object_schema({'path': PATH, 'reason': REASON})}})
TOOLS = (ToolSpec(name="paths_preview", description="Проекция путей без записи. include_links: C#, UID, оба конца переноса, вычисляемые и недоступные ссылки.",
                  args=ARGS, result=RESULT, effects="read", idempotent=True, requires_preview=False,
                  errors=("invalid_input", "not_found", "conflict", "denied"), availability="*",
                  limits={"max_file_bytes": MAX_FILE_BYTES}),)
