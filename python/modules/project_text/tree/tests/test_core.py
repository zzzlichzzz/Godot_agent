"""D20 native files-first order and file-only quota, including empty dirs."""


def test_files_first_empty_dirs_and_quota():
    from python.modules.project_text.tree.domain import core
    entries = [{"path": "z.txt", "type": "file"}, {"path": "a", "type": "dir"},
               {"path": "a/b.gd", "type": "file"}, {"path": "empty", "type": "dir"}]
    tree = core.build(entries, "", max_entries=1)
    assert tree == {"path": "res://", "type": "dir", "count": 1, "children": [
        {"path": "res://z.txt", "type": "file", "count": 1, "children": []},
        {"path": "res://a", "type": "dir", "count": 0, "children": []}]}


def test_public_extension_filter_does_not_select_extensionless_files():
    from python.modules.project_text.shared.extensions import normalize_only_exts
    from python.modules.project_text.tree.domain import core

    entries = [{"path": name, "type": "file"} for name in ("README", "Actor.CS", "x.my-lang", "Actor.CS.uid")]

    def paths(values):
        tree = core.build(entries, "", only_exts=normalize_only_exts(values))
        return [row["path"] for row in tree["children"]]

    assert paths(None) == ["res://Actor.CS", "res://README", "res://x.my-lang"]
    assert paths(["", ".", " "]) == paths([]) == []
    assert paths(["", "cs", ".CS"]) == ["res://Actor.CS"]
    assert paths(["my-lang"]) == paths([".my-lang"]) == ["res://x.my-lang"]
