"""Real urllib/http.client wire path without live sockets or downloaded code."""
import hashlib
import http.client
import io
import json
import ssl
from types import SimpleNamespace

import pytest

from python.formats import addon_release as policy
from python.substrate.deployment import releases

BODY = b'verified release archive\x00\r\n'
ASSET = ('https://github.com/zzzlichzzz/Godot_agent/releases/download/v0.10.3/'
         'godot-agent-v0.10.3-windows-x86_64.zip')
FINAL = 'https://release-assets.githubusercontent.com/verified/release.zip'


def wire(monkeypatch, *, reject_close=True, location=FINAL, archive=BODY, idle_failure=False):
    observed = SimpleNamespace(sockets=[], connections=[])
    metadata = json.dumps({'tag_name': 'v0.10.3', 'assets': [{
        'name': ASSET.rsplit('/', 1)[-1], 'browser_download_url': ASSET,
        'digest': 'sha256:' + hashlib.sha256(BODY).hexdigest()}]}).encode()

    class Socket:
        def __init__(self, host):
            self.host, self.sent, self.streams, self.closed = host, b'', [], False

        def sendall(self, data):
            self.sent += bytes(data)

        def makefile(self, mode):
            assert mode == 'rb'
            if (reject_close and self.host == 'github.com'
                    and b'\r\nconnection: close\r\n' in self.sent.lower()):
                raise TimeoutError('forced Connection: close stalls release headers')
            if self.host == 'api.github.com':
                status, headers, body = '200 OK', b'', metadata
            elif self.host == 'github.com':
                status, headers, body = '302 Found', b'Location: ' + location.encode() + b'\r\n', b''
            else:
                assert self.host == 'release-assets.githubusercontent.com'
                status, headers, body = '200 OK', b'', archive
            host = self.host

            class Stream(io.BytesIO):
                def read1(self, size=-1):
                    if idle_failure and host == 'release-assets.githubusercontent.com':
                        raise TimeoutError('simulated archive idle timeout')
                    return super().read1(size)

            stream = Stream(b'HTTP/1.1 ' + status.encode() + b'\r\n' + headers
                            + f'Content-Length: {len(body)}\r\n\r\n'.encode() + body)
            self.streams.append(stream)
            return stream

        def close(self):
            self.closed = True

    def connect(connection):
        assert connection.timeout == 20
        assert connection._context.verify_mode == ssl.CERT_REQUIRED
        assert connection._context.check_hostname
        connection.sock = Socket(connection.host)
        observed.sockets.append(connection.sock)
        observed.connections.append(connection)

    def no_plain_http(connection):
        raise AssertionError('plain HTTP must never be opened')

    monkeypatch.setattr(http.client.HTTPSConnection, 'connect', connect)
    monkeypatch.setattr(http.client.HTTPConnection, 'connect', no_plain_http)
    monkeypatch.setattr(releases, 'current_platform', lambda: 'windows-x86_64')
    monkeypatch.setattr(releases.urllib.request, 'getproxies', lambda: {})
    return observed


def test_real_wire_download_omits_forced_close_and_closes_every_connection(tmp_path, monkeypatch):
    observed = wire(monkeypatch)
    target = tmp_path / 'release.zip'
    target.write_bytes(b'previous verified archive')
    info = releases.latest(policy)
    releases.download(info, target, policy)
    assert info['download_url'] == ASSET
    assert target.read_bytes() == BODY
    assert not list(tmp_path.glob('*.download-tmp'))
    assert [s.host for s in observed.sockets] == [
        'api.github.com', 'github.com', 'release-assets.githubusercontent.com']
    for sock in observed.sockets:
        assert b'\r\nconnection: close\r\n' not in sock.sent.lower()
        assert b'\r\nUser-Agent: Godot-Agent-Updater\r\n' in sock.sent
        assert b'\r\nHost: ' + sock.host.encode() + b'\r\n' in sock.sent
        assert sock.sent.startswith(b'GET ') and sock.sent.endswith(b'\r\n\r\n')
        assert sock.closed and all(stream.closed for stream in sock.streams)
    assert all(connection.sock is None for connection in observed.connections)


def test_wire_probe_detects_restored_stdlib_forced_close(tmp_path, monkeypatch):
    observed = wire(monkeypatch)
    monkeypatch.setattr(releases.ReleaseHTTPSConnection, 'putheader', http.client.HTTPSConnection.putheader)
    target = tmp_path / 'release.zip'
    target.write_bytes(b'previous verified archive')
    info = releases.latest(policy)
    with pytest.raises(TimeoutError, match='forced Connection: close'):
        releases.download(info, target, policy)
    assert [s.host for s in observed.sockets] == ['api.github.com', 'github.com']
    assert all(sock.closed for sock in observed.sockets)
    assert target.read_bytes() == b'previous verified archive'
    assert not list(tmp_path.glob('*.download-tmp'))


def test_https_handler_does_not_require_legacy_hostname_switch(tmp_path, monkeypatch):
    wire(monkeypatch)
    handler = releases.ReleaseHTTPSHandler()
    # Python 3.12+ removed this redundant switch; the SSLContext is authoritative.
    if hasattr(handler, '_check_hostname'):
        del handler._check_hostname
    opener = releases.urllib.request.build_opener(handler, releases.ReleaseRedirect())
    monkeypatch.setattr(releases, 'open_release', lambda request, timeout: opener.open(request, timeout=timeout))
    target = tmp_path / 'release.zip'
    releases.download(releases.latest(policy), target, policy)
    assert target.read_bytes() == BODY


@pytest.mark.parametrize('idle_failure', [False, True])
def test_wire_failure_closes_response_and_preserves_verified_archive(tmp_path, monkeypatch, idle_failure):
    observed = wire(monkeypatch, archive=b'altered archive', idle_failure=idle_failure)
    target = tmp_path / 'release.zip'
    target.write_bytes(b'previous verified archive')
    info = releases.latest(policy)
    error, message = ((TimeoutError, 'idle timeout') if idle_failure
                      else (ValueError, 'checksum mismatch'))
    with pytest.raises(error, match=message):
        releases.download(info, target, policy)
    assert len(observed.sockets) == 3
    assert all(sock.closed and all(stream.closed for stream in sock.streams)
               for sock in observed.sockets)
    assert all(connection.sock is None for connection in observed.connections)
    assert target.read_bytes() == b'previous verified archive'
    assert not list(tmp_path.glob('*.download-tmp'))


@pytest.mark.parametrize('location', [
    'http://github.com/release.zip', 'https://127.0.0.1/release.zip',
    'https://169.254.169.254/latest', 'https://untrusted.example/release.zip',
    'https://github.com.untrusted.example/release.zip',
    'https://user:password@github.com/release.zip', 'https://github.com:444/release.zip',
])
def test_wire_redirect_policy_still_refuses_before_second_origin(tmp_path, monkeypatch, location):
    observed = wire(monkeypatch, reject_close=False, location=location)
    target = tmp_path / 'release.zip'
    target.write_bytes(b'previous verified archive')
    info = releases.latest(policy)
    with pytest.raises(ValueError, match='Untrusted release redirect'):
        releases.download(info, target, policy)
    assert [s.host for s in observed.sockets] == ['api.github.com', 'github.com']
    assert all(sock.closed for sock in observed.sockets)
    assert target.read_bytes() == b'previous verified archive'
    assert not list(tmp_path.glob('*.download-tmp'))
