from python.kernel.paths import PathPolicy
from python.modules.context.local_editor.projection import editor_fields, metadata_references, with_revision


def test_editor_projection_drops_private_paths_and_unapproved_fields():
    raw = {
        "current_scene": "res://open.tscn",
        "open_scenes": ["res://open.tscn", "res://Addons/other/hidden.tscn", "res://../outside.tscn"],
        "selected_nodes": [".", "Child/Marker", "../Sibling", "/root/Other"],
        "script": "not part of the projection",
        "properties": {"text": "not part of the projection"},
    }
    fields = editor_fields(raw, PathPolicy())
    assert fields == {"current_scene": "res://open.tscn", "open_scenes": ["res://open.tscn"],
                      "selected_nodes": [".", "Child/Marker"]}
    snapshot = with_revision(fields, None)
    revision = snapshot["revision"]
    assert with_revision(fields, revision) == {"revision": revision, "unchanged": True}
    assert with_revision(dict(fields, selected_nodes=[]), revision)["revision"] != revision


def test_metadata_lookup_is_exact_and_ignores_comments_and_embedded_strings():
    raw = (b'[recent_files]\nscenes=PackedStringArray("res://room.tscn", "res://caf\\u00e9.tscn")\n'
           b'; scenes=["res://gone.tscn"]\nnotes="contains \\"res://private.tscn\\""\n')
    assert metadata_references(raw, "res://room.tscn")
    assert metadata_references(raw, "res://caf\u00e9.tscn")
    for path in ("res://oom.tscn", "res://room", "res://gone.tscn", "res://private.tscn"):
        assert not metadata_references(raw, path)
