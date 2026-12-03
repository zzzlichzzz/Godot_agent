"""The pointer-containment lane must use actual host links, not a Windows shell."""
import os
from types import SimpleNamespace

from tests.path_links import create_directory_link, is_junction
from tests.py.security import test_project_text_entries as security


def test_directory_pointer_security_has_no_cmd_dependency(tmp_path, monkeypatch):
    calls = []

    def unavailable_cmd(*args, **kwargs):
        raise FileNotFoundError(2, "Windows command processor unavailable", "cmd")

    def actual_host_link(target, link):
        create_directory_link(target, link)
        assert os.path.samefile(target, link)
        assert is_junction(link) if os.name == "nt" else link.is_symlink()
        calls.append((target, link))

    # Only the test's process view is replaced. Production IO and client calls
    # remain real; the original complete security assertions still execute.
    monkeypatch.setattr(security, "subprocess", SimpleNamespace(run=unavailable_cmd), raising=False)
    monkeypatch.setattr(security, "create_directory_link", actual_host_link, raising=False)
    security.test_real_junctions_are_neither_yielded_nor_followed(tmp_path)
    assert len(calls) == 4
    assert all((target / "a.txt").read_bytes() == b"secret" for target, _link in calls)
