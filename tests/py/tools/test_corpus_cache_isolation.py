"""Corpus agents must not inherit the developer's external or bundled API cache."""
import json
from types import SimpleNamespace

import pytest

from python.runtime import bootstrap
from python.substrate.store.api_cache_store import ApiCacheStore
from tools import snapshot_diff as snapshot


HOST = {'HostOnly': {'inherits': 'Node'}}
BUNDLED = {'BundledOnly': {'inherits': 'Node'}}
LOCAL = {'FixtureOnly': {'inherits': 'Node'}}


def cache_file(path, classes, version):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'classes': classes, 'godot_version': version}), encoding='utf-8')


@pytest.mark.parametrize('host', ['state', 'bundled'])
@pytest.mark.parametrize('local', ['missing', 'empty', 'broken', 'valid'])
def test_corpus_uses_only_fixture_cache_and_preserves_other_ports(tmp_path, monkeypatch, host, local):
    fixture = tmp_path / 'projects' / 'fixture'
    fixture.mkdir(parents=True)
    local_path = fixture / '.agent_history' / 'godot_api_cache.json'
    if local == 'broken':
        local_path.parent.mkdir()
        local_path.write_bytes(b'not JSON')
    elif local != 'missing':
        cache_file(local_path, LOCAL if local == 'valid' else {}, 'fixture-version')
    addon = tmp_path / 'addon'
    cache_file(addon / 'agent_api_cache' / 'default_api_cache.json', BUNDLED, 'bundled-version')
    external = ApiCacheStore(fixture, state_dir=tmp_path / 'state', addon_dir=addon)
    if host == 'state':
        cache_file(external.cache_path, HOST, 'host-version')
    before = {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
    files = bootstrap.DiskFileSystem(fixture)
    reads = []
    read_raw = files.read_raw

    def observed_read(path):
        reads.append(path)
        return read_raw(path)

    monkeypatch.setattr(files, 'read_raw', observed_read)
    defaults = {'fs': files, 'api_cache': external, 'writer': object(),
                'paths_fs': object(), 'unrelated_port': object()}
    calls, supplied = [], []

    def default_ports(project_root, profile, state_dir=None):
        calls.append((project_root, profile, state_dir))
        return defaults.copy()

    def build_agent(project_root, profile='headless', ports=None, state_dir=None):
        ports = default_ports(project_root, profile, state_dir) if ports is None else ports
        supplied.append(ports)

        def call(tool, args):
            assert tool == 'cache_probe' and args == {}
            classes, version = ports['api_cache'].snapshot()
            return {'ok': True, 'result': {'classes': ports['api_cache'].classes(),
                                         'snapshot_classes': classes, 'version': version}}
        return SimpleNamespace(call=call)

    monkeypatch.setattr(bootstrap, 'default_ports', default_ports)
    monkeypatch.setattr(bootstrap, 'build_agent', build_agent)
    monkeypatch.setattr(snapshot, 'FIXTURES', fixture.parent)
    folder = tmp_path / 'corpus'
    folder.mkdir()
    expected = LOCAL if local == 'valid' else {}
    record = {'id': 'isolated-cache', 'fixture': 'fixture', 'tool': 'cache_probe', 'args': {},
              'expect': {'ok': True, 'result': {'classes': expected, 'snapshot_classes': expected,
                  'version': 'fixture-version' if local == 'valid' else ''}}}
    (folder / 'case.json').write_text(json.dumps(record), encoding='utf-8')

    agents = {}
    assert snapshot.run_corpus(agents, folder, {'cache_probe'}) == (1, 1, [])
    assert len(supplied) == 1 and calls == [(fixture, 'headless', None)]
    ports = supplied[0]
    assert set(ports) == set(defaults)
    assert all(ports[key] is value for key, value in defaults.items() if key != 'api_cache')
    assert ports['api_cache'] is not external and defaults['api_cache'] is external
    assert ports['api_cache'].files is files
    assert ports['api_cache'].cache_path == local_path
    assert reads and set(reads) == {'.agent_history/godot_api_cache.json'}
    assert all(path.read_bytes() == raw for path, raw in before.items())
    assert snapshot.run_corpus(agents, folder, {'cache_probe'}) == (1, 1, [])
    assert len(supplied) == 1 and len(calls) == 1


def test_production_defaults_retain_external_and_bundled_fallback(tmp_path, monkeypatch):
    project = tmp_path / 'project'
    project.mkdir()
    addon = tmp_path / 'addon'
    cache_file(addon / 'agent_api_cache' / 'default_api_cache.json', BUNDLED, 'bundled-version')
    monkeypatch.setattr(bootstrap, 'AGENT_DIR', str(addon))
    cache = bootstrap.default_ports(project, 'test', tmp_path / 'state')['api_cache']
    assert cache.snapshot() == (BUNDLED, 'bundled-version')
    cache_file(cache.cache_path, HOST, 'host-version')
    assert cache.snapshot() == (HOST, 'host-version')
