"""C.23 real disk/client/metadata routing; no public resource dispatch."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
CORPUS = ROOT / "fixtures/corpus/editing/resource_ops"
RECORDS = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CORPUS.glob("[0-9]*.json"))]


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r["id"])
def test_native_client(record):
    from tools.probe import resource_corpus_answer
    assert resource_corpus_answer(record) == record["expect"]


def test_captured_case_alias_preserves_fixture_identity(tmp_path):
    from tools.probe import _resource_capture_identity, _tree
    record = next(r for r in RECORDS if r['id'] == 'expanded-resource2')
    source = CORPUS / 'projects/schema'
    before = _tree(source)
    project = tmp_path / 'copied'
    shutil.copytree(source, project)
    _resource_capture_identity(project, record)
    assert (project / 'data.TRES').samefile(project / 'data.tres')
    assert (project / 'data.TRES').read_bytes() == before['data.tres']
    if os.name != 'nt':
        assert (project / 'data.TRES').is_symlink()
        assert os.readlink(project / 'data.TRES') == 'data.tres'
    _resource_capture_identity(project, record)
    assert _tree(source) == before


def test_captured_case_alias_refuses_conflicting_identity(tmp_path, monkeypatch):
    from tools.probe import _resource_capture_identity, _tree
    record = next(r for r in RECORDS if r['id'] == 'expanded-resource2')
    shutil.copytree(CORPUS / 'projects/schema', tmp_path / 'copied')
    project = tmp_path / 'copied'
    if os.name != 'nt':
        (project/'data.TRES').write_bytes(b'conflicting file')
    else:
        # A case-insensitive host cannot create two distinct names with this spelling.
        original = Path.exists
        monkeypatch.setattr(Path, 'exists', lambda p: True if p == project/'data.TRES' else original(p))
        monkeypatch.setattr(Path, 'samefile', lambda *args: False)
    before = _tree(project)
    with pytest.raises(ValueError, match='capture identity conflict'):
        _resource_capture_identity(project, record)
    assert _tree(project) == before


@pytest.mark.parametrize('field,value', [
    ('fixture', 'other'), ('internal_call', {}), ('native_call', {}),
    ('input', {'resource': 'res://other.TRES'}),
])
def test_captured_case_alias_rejects_changed_provenance(tmp_path, field, value):
    from tools.probe import _resource_capture_identity
    record = next(r for r in RECORDS if r['id'] == 'expanded-resource2')
    with pytest.raises(ValueError, match='capture identity shape changed'):
        _resource_capture_identity(tmp_path, dict(record, **{field: value}))
    assert list(tmp_path.iterdir()) == []


def test_captured_case_alias_does_not_invent_missing_target(tmp_path):
    from tools.probe import _resource_capture_identity
    record = next(r for r in RECORDS if r['id'] == 'expanded-resource2')
    with pytest.raises(ValueError, match='capture identity target missing or linked'):
        _resource_capture_identity(tmp_path, record)
    assert list(tmp_path.iterdir()) == []


def test_resource_client_retains_native_case_semantics_without_adapter(tmp_path):
    from tools.probe import resource_client, _tree
    record = next(r for r in RECORDS if r['id'] == 'expanded-resource2')
    project = tmp_path / 'copied'
    shutil.copytree(CORPUS / 'projects/schema', project)
    before = _tree(project)
    answer = resource_client(project, record['input'], 'normalize_action')
    if os.name == 'nt':
        assert answer == record['expect']
    else:
        assert not (project/'data.TRES').exists()
        assert answer['ok'] is False and answer['kind'] == 'not_found', answer
    assert _tree(project) == before


def test_tool_less_with_corpus_reaches_snapshot(monkeypatch):
    spec = importlib.util.spec_from_file_location("c23_selfcheck", ROOT / "tools/selfcheck.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    calls = []
    monkeypatch.setattr(gate, "_spec", lambda _: (SimpleNamespace(
        provides_tools=(), contributes_to=("write_preview",), corpus="corpus"), ""))
    monkeypatch.setattr(gate, "run_check", lambda name, args: calls.append((name, args)) or ("ok", "кейсов 185"))
    assert gate.check_corpus("editing.resource_ops") == ("ok", "кейсов 185")
    assert calls == [("corpus", ["tools/snapshot_diff.py", "editing.resource_ops"])]


def test_internal_route_compares_exact_error_text(monkeypatch, tmp_path):
    import tools.probe as probe
    import tools.snapshot_diff as diff
    record = next(r for r in RECORDS if not r["expect"]["ok"])
    (tmp_path / "001.json").write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(probe, "resource_corpus_answer", lambda _: dict(record["expect"], message="wrong"))
    total, passed, failed = diff.run_corpus({}, tmp_path, {"resource_ops"})
    assert total == 1 and passed == 0 and len(failed) == 1
    assert "message" in failed[0]


def test_bootstrap_port_inventory_and_no_public_tools(tmp_path):
    from python.modules.editing.resource_ops.module import MODULE
    from python.modules.editing.resource_ops.ports import ResourceRead
    from python.runtime.bootstrap import default_ports, build_agent
    ports = default_ports(str(tmp_path), "test", str(tmp_path / "state"))
    assert set(ports) == {"gd_lint", "node_diff", "fs", "paths_fs", "api_cache", "librarian", "chat_gateway", "native_planner", "journal",
                          "writer", "backups", "lock", "editor", "resource_read", "project_text_fs"}
    assert isinstance(ports["resource_read"], ResourceRead)
    assert MODULE.provides_tools == ()
    agent = build_agent(str(tmp_path), "test", ports=ports)
    assert "editing.resource_ops" not in agent.disabled()
    for name in ("resource_ops", "edit_resource"):
        assert agent.call(name, {})["kind"] == "unknown_tool"
