"""Bounded public view; the internal builder retains its original limits."""
from python.kernel.tool_spec import ToolSpec

MAX_FILES = 500
NODE = {"type": "object", "properties": {
    "path": {"type": "string"}, "type": {"type": "string", "enum": ["dir", "file"]},
    "children": {"type": "array", "items": {"$ref": "#/$defs/node"}},
    "count": {"type": "integer", "minimum": 0}},
    "required": ["path", "type", "children", "count"], "additionalProperties": False}
TREE = ToolSpec(
    name="tree", description=("List permitted project files and directories under res://. "
        f"max_entries: 1–{MAX_FILES} files (default 200). If truncated, query smaller subdirs "
        "separately or reduce max_depth; only_exts filters the output."),
    args={"type": "object", "properties": {
        "subdir": {"type": "string", "default": "res://", "maxLength": 1024,
                   "description": "Project directory: scripts/player/ or res://scripts/player. Returns res:// paths."},
        "max_depth": {"type": "integer", "minimum": 0, "maximum": 12, "default": 3,
                      "description": "0 lists only files directly in subdir."},
        "max_entries": {"type": "integer", "minimum": 1, "maximum": MAX_FILES, "default": 200,
                        "description": f"At most {MAX_FILES} files per call; directories have a separate node limit."},
        "only_exts": {"type": "array", "maxItems": 64,
                       "items": {"type": "string", "maxLength": 32},
                       "description": "Extensions may be written as 'cs' or '.cs'; an empty or unknown value matches no files."}},
        "additionalProperties": False},
    result=dict(NODE, properties=dict(NODE["properties"], truncated={"type": "boolean"}),
                required=NODE["required"] + ["truncated"], **{"$defs": {"node": NODE}}),
    effects="read", idempotent=True, errors=("invalid_input", "not_found", "denied"),
    limits={"max_depth": 12, "max_entries": MAX_FILES, "max_nodes": 600, "max_scanned": 4096})
TOOLS = (TREE,)
