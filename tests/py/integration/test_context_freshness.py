"""A long-lived editor agent must never mix projects, sessions or open scenes."""
import hashlib
import json
import socket

import pytest

from python.kernel.errors import AppError
from python.runtime.bootstrap import build_agent
from python.substrate.editor.client import PORT_FILE_ENV
from tests.py.integration.fake_editor import ANSWERS, SCENE, SELECTION, STATE, FakeEditor


def bridge(root, label):
    digest = hashlib.md5((root.as_posix() + '/').encode(), usedforsecurity=False).hexdigest()
    return FakeEditor(token='fixture-' + label, project_hash=digest, answers=dict(
        ANSWERS, editor_state=dict(STATE, project_hash=digest),
        editor_selection=dict(SELECTION, node_path='/root/Main/' + label)))


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / 'Проект A'
    root.mkdir()
    (root / 'project.godot').write_bytes(b'config_version=5\n')
    port = tmp_path / 'port.json'
    monkeypatch.setenv(PORT_FILE_ENV, str(port))
    ports = {}
    agent = build_agent(root, profile='editor', state_dir=tmp_path / 'state',
                        configure_ports=lambda values, _: ports.update(values))
    try:
        yield root, port, agent, ports['editor']
    finally:
        ports['editor'].close()


def check(agent, *, node=None, reason=None):
    answer = agent.call('context', dict(sections=['tools', 'editor']))
    assert answer['ok'], answer
    result = answer['result']
    if reason:
        assert result['available'] == ['tools'] and set(result['sections']) == {'tools'}
        assert result['unavailable'] == [dict(name='editor', reason=reason)]
        assert '/root/Main/' not in str(result)
        return
    assert result['available'] == ['editor', 'tools'] and result['unavailable'] == []
    assert result['sections']['editor']['selection']['node_path'] == '/root/Main/' + node


@pytest.mark.parametrize('has_digest', [True, False])
def test_agent_root_is_authoritative_even_without_digest_in_port_file(project, has_digest):
    root, port, agent, _ = project
    with bridge(root.parent / 'B', 'Foreign') as other:
        other.write_port_file(port)
        if not has_digest:
            raw = json.loads(port.read_bytes())
            del raw['project_hash']
            port.write_text(json.dumps(raw), encoding='utf-8')
        check(agent, reason='wrong_project')
        assert not any('verb' in frame for frame in other.frames)


def test_state_project_must_match_handshake(project):
    root, port, agent, _ = project
    with bridge(root, 'A') as current:
        current.write_port_file(port)
        current.answers['editor_state']['project_hash'] = 'different'
        check(agent, reason='wrong_project')
        assert all(f.get('verb') != 'editor_selection' for f in current.frames)


def test_live_connection_does_not_outlast_port_file(project):
    root, port, agent, _ = project
    with bridge(root, 'A') as one, bridge(root, 'B') as two:
        one.write_port_file(port)
        check(agent, node='A')
        assert [f.get('verb') for f in one.frames[1:]] == ['editor_ping', 'editor_state', 'editor_selection']
        two.write_port_file(port)
        check(agent, node='B')
        assert len(one.frames) == 4
        port.unlink()
        check(agent, reason='no_bridge')
        assert len(two.frames) == 4
        one.write_port_file(port)
        check(agent, node='A')
        assert one.connections == 2


def test_last_timeout_cannot_lend_its_reply_to_the_next_call(project, monkeypatch):
    root, port, _, client = project
    with bridge(root, 'A') as current:
        current.write_port_file(port)
        read = client._read

        def expired(sock):
            if client._session is None:
                return read(sock)  # hello
            # Simulate a deadline expiring with a late reply in the socket.
            assert sock.recv(1, socket.MSG_PEEK)
            raise socket.timeout()

        with monkeypatch.context() as patch:
            patch.setattr(client, '_read', expired)
            with pytest.raises(AppError) as error:
                client.call('editor_selection')
            assert error.value.details == {'reason': 'timeout'} and current.connections == 2
        current.answers['editor_selection'] = dict(SELECTION, node_path='/root/Main/B')
        assert client.call('editor_selection')['node_path'] == '/root/Main/B'
        assert current.connections == 3


@pytest.mark.parametrize('after', ['editor_ping', 'editor_state', 'editor_selection'])
def test_restart_during_request_invalidates_entire_snapshot(project, monkeypatch, after):
    root, port, agent, client = project
    with bridge(root, 'A') as one, bridge(root, 'B') as two:
        one.write_port_file(port)
        read = client.call

        def switch(verb, args=None):
            reply = read(verb, args)
            if verb == after:
                two.write_port_file(port)
            return reply

        with monkeypatch.context() as patch:
            patch.setattr(client, 'call', switch)
            check(agent, reason='engine_down')
        check(agent, node='B')


@pytest.mark.parametrize('case', ['new_scene', 'inactive', 'many_active', 'cleared_during_switch'])
def test_inconsistent_scene_and_selection_are_unavailable(project, monkeypatch, case):
    root, port, agent, client = project
    with bridge(root, 'A') as current:
        current.write_port_file(port)
        state = current.answers['editor_state']
        if case == 'new_scene':
            current.answers['editor_selection']['scene'] = 'res://other.tscn'
        elif case == 'inactive':
            state['open_scenes'] = [dict(SCENE, active=False)]
        elif case == 'many_active':
            state['open_scenes'] = [SCENE, dict(SCENE, path='res://other.tscn')]
        else:
            read = client.call

            def switch(verb, args=None):
                if verb == 'editor_selection':
                    state.update(active_scene=None, open_scenes=[])
                    current.answers[verb] = dict(scene=None, node_path=None, script=None, properties=[])
                return read(verb, args)

            monkeypatch.setattr(client, 'call', switch)
        check(agent, reason='engine_down')
