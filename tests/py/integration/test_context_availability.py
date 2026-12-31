"""A failed source leaves independent requested sections usable. Never read unrequested data."""
import pytest

from python.kernel.errors import AppError
from python.modules.context.gather import app
from python.modules.context.shared.context_section import ContextSection
from python.runtime.bootstrap import build_agent
from tests.py.integration.test_context_contributions import _ctx


@pytest.mark.parametrize('failure', [PermissionError(), OSError(), AppError('unavailable', 'private reason'),
                                     AppError('engine_down', 'private reason')])
def test_failed_project_read_is_not_a_missing_project_or_failed_call(monkeypatch, failure):
    ctx, fs = _ctx()
    reads = []

    def fail(path):
        reads.append(path)
        raise failure

    monkeypatch.setattr(fs, 'read_text', fail)
    result = app.call('context', dict(sections=['tools', 'project', 'runtime']), ctx)
    assert result['available'] == ['tools'] and 'private reason' not in str(result)
    assert result['unavailable'] == [dict(name='project', reason='fs_unavailable'),
                                     dict(name='runtime', reason='no_module')]
    assert reads == ['project.godot']
    assert set(result) == {'sections', 'available', 'unavailable', 'cost'}


def test_missing_project_is_still_a_valid_directory(monkeypatch):
    ctx, fs = _ctx()
    monkeypatch.setattr(fs, 'read_text', lambda _: (_ for _ in ()).throw(FileNotFoundError()))
    result = app.call('context', dict(sections=['project']), ctx)
    assert result['sections']['project']['project_file'] is None and not result['unavailable']


@pytest.mark.parametrize('failure,reason', [('unavailable', 'fs_unavailable'), ('engine_down', 'fs_unavailable'),
                                            ('denied', 'denied'), ('os_error', 'denied'), ('disabled', 'no_module'),
                                            ('missing', 'no_module'), (None, None)])
def test_optional_brief_distinguishes_disabled_reader_from_read_failure(tmp_path, monkeypatch, failure, reason):
    root = tmp_path / 'game'
    root.mkdir()
    if failure != 'missing':
        (root / 'AGENT_ARCHITECTURE.md').write_bytes(b'Project map')
    calls, ports = [], {}
    agent = build_agent(root, profile='test', state_dir=tmp_path / 'state',
                        settings={'disabled_modules': ['project_text.read'] if failure == 'disabled' else []},
                        configure_ports=lambda values, _: ports.update(values))
    reader = ports['project_text_fs']
    read = reader.read_text

    def observe(path):
        calls.append(path)
        if failure == 'os_error':
            raise OSError('private reason')
        if failure in ('unavailable', 'engine_down', 'denied'):
            raise AppError(failure, 'private reason')
        return read(path)

    monkeypatch.setattr(reader, 'read_text', observe)
    reply = agent.call('context', dict(sections=['architecture', 'tools'], include_sources=True))
    assert reply['ok'] and 'private reason' not in str(reply)
    result = reply['result']
    assert result['sources'] == dict(tools='registry', architecture='none' if failure == 'disabled' else 'fs')
    no_read = failure in ('disabled', 'missing')
    assert calls == ([] if no_read else ['AGENT_ARCHITECTURE.md'])
    if failure:
        assert result['available'] == ['tools']
        assert result['unavailable'] == [dict(name='architecture', reason=reason)]
    else:
        assert result['sections']['architecture']['summary'] == 'Project map'


@pytest.mark.parametrize('kind', ['unavailable', 'engine_down', 'not_found'])
def test_environmental_error_from_contribution_is_local(kind):
    def fail(_):
        raise AppError(kind, 'hidden', details={'reason': 'private reason'})

    ctx, _ = _ctx(ContextSection('editor', fail))
    result = app.call('context', dict(sections=['tools', 'editor', 'project']), ctx)
    assert list(result['sections']) == ['tools', 'project']
    assert result['unavailable'] == [dict(name='editor', reason=kind)]
    assert 'hidden' not in str(result) and 'private reason' not in str(result)


@pytest.mark.parametrize('kind', ['denied', 'invalid_input'])
def test_denials_and_input_errors_remain_errors(kind):
    def fail(_):
        raise AppError(kind, 'refused')

    ctx, _ = _ctx(ContextSection('editor', fail))
    with pytest.raises(AppError) as exc:
        app.call('context', dict(sections=['tools', 'editor']), ctx)
    assert exc.value.kind == kind


@pytest.mark.parametrize('missing', ['editor', 'runtime', 'project', None])
def test_source_map_is_opt_in_and_does_not_add_reads(tmp_path, monkeypatch, missing):
    calls, ports = [], {}
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', str(tmp_path / 'exchange'))
    agent = build_agent(tmp_path / 'project', profile='cli', state_dir=tmp_path / 'state', local_editor=True,
                        configure_ports=lambda values, _: ports.update(values))

    def collect(name):
        calls.append(name)
        if name == missing:
            raise AppError('unavailable', 'failed', details={'reason': 'no_bridge'})
        return {'running': False, 'current_scene': 'res://A.tscn'}

    monkeypatch.setattr(ports['fs'], 'read_text', lambda path: collect('project'))
    monkeypatch.setattr(ports['local_editor'], 'snapshot', collect)
    sections = ['runtime', 'project', 'tools', 'editor']
    out = agent.call('context', dict(sections=sections, include_sources=True))
    assert out['ok'], out
    result = out['result']
    assert calls == ['runtime', 'project', 'editor']
    assert result['sources'] == dict(editor='local_editor', runtime='local_editor', project='fs', tools='registry')
    assert result['available'] == sorted(set(sections) - {missing})
    assert result['unavailable'] == ([] if not missing else [
        dict(name=missing, reason='fs_unavailable' if missing == 'project' else 'no_bridge')])
    calls.clear()
    assert agent.call('context', dict(sections=['tools'], include_sources=True))['result']['sources'] == {'tools': 'registry'}
    assert calls == []
