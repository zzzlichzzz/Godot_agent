"""C.21 single read tool, strict D1/D4 schemas and no helper tools."""
import importlib

import pytest

from python.kernel.schema import validate


def spec():
    return importlib.import_module("python.modules.editing.paths_preview.tools").TOOLS[0]


def test_single_native_public_tool():
    tools = importlib.import_module("python.modules.editing.paths_preview.tools").TOOLS
    module = importlib.import_module("python.modules.editing.paths_preview.module").MODULE
    assert len(tools) == 1 and module.provides_tools == ("paths_preview",)
    assert module.requires_ports == ("paths_fs",)
    assert tools[0].effects == "read" and tools[0].idempotent is True
    assert tools[0].requires_preview is False and tools[0].availability == "*"
    assert tools[0].limits["max_file_bytes"] == 5 * 1024 * 1024


def test_exact_result_schema_without_machine_paths_bytes_or_candidate_text():
    schema = spec().result
    fields = {"old_path", "new_path", "is_directory", "file_count", "reference_count", "files", "source_text"}
    assert set(schema["required"]) == fields
    assert set(schema["properties"]) == fields | {"links"}
    assert schema["additionalProperties"] is False
    row = schema["properties"]["files"]["items"]
    assert set(row["properties"]) == {"path", "occurrences", "exact_matches", "rel_matches", "bom"}
    assert row["additionalProperties"] is False
    assert schema["properties"]["source_text"]["type"] == ["string", "null"]


def test_links_are_opt_in_and_only_allow_locations_and_known_statuses():
    assert spec().args['properties']['include_links'] == {'type': 'boolean', 'default': False}
    args = dict(old_path='res://a.gd', new_path='res://b.gd')
    assert not validate(dict(args, include_links=True), spec().args)
    assert validate(dict(args, include_links=1), spec().args)
    schema = spec().result['properties']['links']
    assert set(schema['required']) == {'changed_paths', 'dynamic', 'uid_references', 'unavailable'}
    location = dict(path='res://c.gd', line=1)
    valid = dict(changed_paths=list(args.values()), dynamic=[location], uid_references=[dict(location, uid='uid://abc')],
                 unavailable=[dict(path='res://x.gd', reason='too_large')])
    assert not validate(valid, schema)
    assert validate(dict(valid, text='secret'), schema)
    assert validate(dict(valid, dynamic=[dict(location, line=0)]), schema)
    assert validate(dict(valid, unavailable=[dict(path='res://x.gd', reason='other')]), schema)
    assert validate(dict(valid, uid_references=[dict(location, uid='uid://abc', raw='content')]), schema)


@pytest.mark.parametrize("args", [{}, {"old_path": "res://a"},
    {"old_path": 1, "new_path": "res://b"}, {"old_path": "res://a", "new_path": "res://b", "op": "find"},
    {"old_path": "res://a", "new_path": "res://b", "allow_addons": True}])
def test_rejects_missing_types_and_invented_public_parameters(args):
    assert validate(args, spec().args)
