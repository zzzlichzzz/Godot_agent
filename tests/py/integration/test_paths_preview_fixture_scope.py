"""Keep the frozen uppercase extension in the inventory on case-sensitive hosts."""
import fnmatch

from tests.py.integration import test_paths_preview as preview


def test_fixture_inventory_is_independent_of_host_glob_casing(tmp_path, monkeypatch):
    patterns = []

    class CaseSensitiveGlobPath:
        def __init__(self, path):
            self.path = path

        def __truediv__(self, part):
            return type(self)(self.path / part)

        def __fspath__(self):
            return str(self.path)

        def rglob(self, pattern):
            patterns.append(pattern)
            return (path for path in self.path.rglob("*")
                    if fnmatch.fnmatchcase(path.name, pattern))

    upper = preview.ROOT / "fixtures/projects/corpus/editing/paths_preview/basic/upper.GD"
    assert upper.is_file()
    assert "corpus/editing/paths_preview/basic/upper.GD" in preview.MANIFEST["inputs"]
    monkeypatch.setattr(preview, "ROOT", CaseSensitiveGlobPath(preview.ROOT))
    preview.test_extension_and_addon_filters_are_not_convenience_search(tmp_path)
    assert patterns == ["*"]
