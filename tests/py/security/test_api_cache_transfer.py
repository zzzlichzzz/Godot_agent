"""SEC-API1: bounded cache transport does not weaken HTTP authority or JSON."""
import base64
import gzip
import json
from types import SimpleNamespace

import pytest
from flask import Flask

from python.channels.http.auth import ProjectAuth
from python.channels.http.routes_project import register_project_routes
from python.channels.http.wire_json import WireJSON

TOKEN = 'SYNTHETIC-API-TRANSFER-FIXTURE'
ROUTE = '/project/update_api_cache'
LIMIT = 8 * 1024 * 1024


def packed(raw):
    if not isinstance(raw, bytes):
        raw = json.dumps(raw, ensure_ascii=False).encode('utf-8')
    return base64.b64encode(gzip.compress(raw)).decode('ascii')


@pytest.fixture
def cache_http(tmp_path):
    project, state = tmp_path / 'project', tmp_path / 'profile'
    project.mkdir(); state.mkdir()
    (state / 'godot_agent_token.txt').write_text(TOKEN, 'utf-8')
    app = Flask(__name__); app.json = WireJSON(app)
    ProjectAuth(project, state).install(app)
    calls = []

    def cache(classes=None, version=''):
        if classes is None:
            return dict(has_cache=False, cached_version='')
        calls.append((classes, version))
        return dict(classes_count=len(classes), godot_version=version)

    register_project_routes(app, None, None, SimpleNamespace(cache=cache))
    return app.test_client(), {'X-Agent-Token': TOKEN}, calls, app


def test_large_compressed_classes_and_legacy_dictionary(cache_http):
    http, headers, calls, app = cache_http
    classes = {'Тест': {'description': 'ordinary API text ' * 100_000}}
    assert len(json.dumps(classes).encode()) > 1_000_000
    response = http.post(ROUTE, json=dict(classes_gzip_base64=packed(classes),
        godot_version='synthetic-4.x'), headers=headers)
    assert response.status_code == 200
    assert calls == [(classes, 'synthetic-4.x')]
    assert http.post(ROUTE, json={'classes': {'Node': {}}}, headers=headers).status_code == 200
    assert calls[-1] == ({'Node': {}}, '')
    assert app.config['MAX_CONTENT_LENGTH'] == 1_000_000


@pytest.mark.parametrize('value', [
    None, 42, 'not base64!', base64.b64encode(b'not gzip').decode(),
    packed(b'{"A":{},"A":{}}'), packed(b'{"A":NaN}'),
    packed(b'\xff'), packed(b'{}'), packed(b'[]'), packed(b'{'),
    packed(b'{"A":' + b'[' * 130 + b'0' + b']' * 130 + b'}'),
    base64.b64encode(gzip.compress(b'{"A":{}}')[:-3]).decode(),
    base64.b64encode(gzip.compress(b'{"A":{}}') + b'extra').decode(),
    base64.b64encode(gzip.compress(b'{"A":{}}') * 2).decode(),
    packed(b'{"A":"' + b'x' * LIMIT + b'"}'), 'A' * 900_004,
], ids=['null', 'number', 'base64', 'gzip', 'duplicate', 'nonfinite', 'utf8',
    'empty', 'array', 'partial-json', 'depth', 'truncated', 'trailing',
    'multiple-members', 'expanded-limit', 'encoded-limit'])
def test_invalid_or_excessive_transfer_never_saves(cache_http, value):
    http, headers, calls, _ = cache_http
    response = http.post(ROUTE, json={'classes_gzip_base64': value}, headers=headers)
    assert response.status_code == 400
    assert calls == []


def test_ambiguous_transfer_never_saves(cache_http):
    http, headers, calls, _ = cache_http
    response = http.post(ROUTE, json=dict(classes={'Node': {}},
        classes_gzip_base64=packed({'Other': {}})), headers=headers)
    assert response.status_code == 400 and calls == []


def test_compression_does_not_grant_auth_policy_or_more_wire_bytes(cache_http):
    http, headers, calls, _ = cache_http
    body = dict(classes_gzip_base64=packed({'Node': {}}))
    for supplied in ({}, {'X-Agent-Token': 'SYNTHETIC-WRONG'},
            dict(headers, Origin='http://evil.invalid'), dict(headers, Host='evil.invalid')):
        assert http.post(ROUTE, json=body, headers=supplied).status_code == 403
    for flag in ('allow_addons', 'allow_self_edit'):
        assert http.post(ROUTE, json=dict(body, **{flag: True}), headers=headers).status_code == 403
    assert http.post(ROUTE, data=b' ' * 1_000_001, content_type='application/json',
        headers=headers).status_code == 413
    assert calls == []
