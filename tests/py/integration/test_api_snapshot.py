"""Red before authorized additive snapshot seam; accepted classes untouched."""
import json

import pytest

from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.substrate.fs.godot_io import GodotFiles
from python.substrate.store.api_cache_store import ApiCacheStore


def write(path, version, classes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'godot_version': version, 'classes': classes}), encoding='utf-8')


def test_memoized_classes_unchanged_but_snapshot_fresh(tmp_path):
    project = tmp_path / 'project'
    path = project / '.agent_history/godot_api_cache.json'
    old = {'Old': {'inherits': None}}; new = {'New': {'inherits': None}}
    write(path, 'old', old)
    store = ApiCacheStore(project)
    assert store.classes() == old and store.snapshot() == (old, 'old')
    assert store.snapshot_with_source() == (old, 'old', 'project_cache')
    write(path, 'new', new)
    assert store.classes() == old and store.snapshot() == (new, 'new')
    assert store.snapshot_with_source() == (new, 'new', 'project_cache')
    assert store._classes == old


def test_external_legacy_and_bundled_precedence_same_record(tmp_path):
    project = tmp_path / 'project'; addon = tmp_path / 'addon'
    store = ApiCacheStore(project, state_dir=tmp_path / 'state', addon_dir=addon)
    paths = [store.cache_path, project / '.agent_history/godot_api_cache.json',
             addon / 'agent_api_cache/default_api_cache.json', addon / 'default_api_cache.json']
    for i, path in enumerate(paths):
        write(path, str(i), {'C' + str(i): {'inherits': None}})
    sources = ('state_cache', 'project_cache', 'bundled_cache', 'bundled_cache')
    for i, path in enumerate(paths):
        assert store.snapshot_with_source() == ({'C' + str(i): {'inherits': None}}, str(i), sources[i])
        path.unlink()
    assert store.snapshot_with_source() == ({}, '', 'none')


@pytest.mark.parametrize('raw', [b'{broken', b'[]', b'{"classes":[]}',
                               b'{"godot_version":"x","classes":{}}', b'\xff'])
def test_bad_or_empty_snapshot_no_mkdir(tmp_path, raw):
    project = tmp_path / 'project'; path = project / '.agent_history/godot_api_cache.json'
    path.parent.mkdir(parents=True); path.write_bytes(raw)
    store = ApiCacheStore(project, state_dir=tmp_path / 'absent-state')
    assert store.snapshot() == ({}, '')
    assert store.snapshot_with_source() == ({}, '', 'none')
    assert path.read_bytes() == raw and not (tmp_path / 'absent-state').exists()
    assert not (path.parent / 'snapshots').exists()


def test_missing_snapshot_no_directories(tmp_path):
    project = tmp_path / 'absent-project'
    store = ApiCacheStore(project, state_dir=tmp_path / 'absent-state')
    assert store.snapshot() == ({}, '')
    assert store.snapshot_with_source() == ({}, '', 'none')
    assert not project.exists() and not (tmp_path / 'absent-state').exists()


def test_unavailable_engine_uses_the_version_of_the_bundled_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', str(tmp_path / 'absent-godot'))
    project = tmp_path / 'project'
    project.mkdir()
    store = ApiCacheStore(project, addon_dir=tmp_path / 'addon')
    store.files = GodotFiles(project)
    write(tmp_path / 'addon/default_api_cache.json', 'older', {'Old': {'inherits': None}})
    assert store.snapshot() == ({'Old': {'inherits': None}}, 'older')
    assert store.snapshot_with_source() == ({'Old': {'inherits': None}}, 'older', 'bundled_cache')
    assert not list(project.iterdir())


def test_same_version_extensions_partial_overrides_and_invalid_classdb(tmp_path):
    project = tmp_path / 'project'
    store = ApiCacheStore(project, state_dir=tmp_path / 'state', addon_dir=tmp_path / 'addon')
    stock = {owner: {'methods': {method: [1, 1]}} for owner, method in [
        ('Node', 'get_node'), ('Object', 'call'), ('ClassDB', 'class_get_method_list'), ('SceneTree', 'call_group')]}
    exported = dict(stock, Extension={'inherits': 'Node'})
    active = {'godot_version': '4.8', 'classes': stock}
    calls = []
    class Files:
        def classdb(self):
            calls.append('classdb')
            return active

    store.files = Files()
    write(store.cache_path, '4.8', exported)
    assert store.snapshot_with_source() == (exported, '4.8', 'state_cache')
    write(store.cache_path, '4.6', exported)
    assert store.snapshot_with_source() == (stock, '4.8', 'active_classdb')
    active['classes'] = {'Node': {}}
    assert store.snapshot_with_source() == (exported, '4.6', 'state_cache')
    write(store.cache_path, 'custom', {'Custom': {}})
    assert store.snapshot_with_source() == ({'Custom': {}}, 'custom', 'state_cache')
    assert len(calls) == 3 and not project.exists()


def test_falsy_record_is_retained_and_missing_version_empty(tmp_path):
    project = tmp_path / 'project'; path = project / '.agent_history/godot_api_cache.json'
    write(path, '', {'Some': {}})
    assert ApiCacheStore(project).snapshot() == ({'Some': {}}, '')
    assert ApiCacheStore(project).snapshot_with_source() == ({'Some': {}}, '', 'project_cache')


def test_snapshot_size_limit_exact_and_excess(tmp_path):
    project = tmp_path / 'project'; path = project / '.agent_history/godot_api_cache.json'
    write(path, '4.6', {'C': {'inherits': None}})
    raw = path.read_bytes()
    path.write_bytes(raw + b' ' * (READ_TEXT_MAX_BYTES - len(raw)))
    store = ApiCacheStore(project)
    assert store.snapshot() == ({'C': {'inherits': None}}, '4.6')
    assert store.snapshot_with_source() == ({'C': {'inherits': None}}, '4.6', 'project_cache')
    path.write_bytes(path.read_bytes() + b' ')
    assert store.snapshot() == ({}, '')
    assert store.snapshot_with_source() == ({}, '', 'none')
