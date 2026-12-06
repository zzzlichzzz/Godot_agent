"""Actual native HTTP bytes, native response parsing and real UV Apply input."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import sys
from threading import Thread

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ('editor/native/modeling/client.gd', 'editor/native/modeling/json_exact.gd',
           'editor/native/modeling/json_exact_binary64.gd', 'editor/native/agent_server.gd',
           'editor/native/modeling/inspector.gd', 'editor/native/modeling/ui.gd',
           'editor/native/agent_theme.gd')
IDENTITY = dict(session_id='precision-session', model_id='precision-model', chat_id='manual')
TOKEN = 'fixture-client-precision-token'


def samples():
    pairs = [(.015, 1/3), (math.nextafter(.01, math.inf), 17.123456789),
             (.01, 1_000_000.0), (math.nextafter(1_000_000, 0), math.nextafter(.01, math.inf))]
    rng = random.Random(124)
    pairs.extend((10**rng.uniform(-2, 6), 10**rng.uniform(-2, 6)) for _ in range(64))
    return pairs


def response_samples():
    rng = random.Random(0xB164)
    values = [.015, 1/3, math.nextafter(.01, math.inf), 999999.9999999999,
              math.nextafter(1.0, 0.0), math.nextafter(1.0, math.inf),
              5e-324, -0.0,
              math.nextafter(0.0, -math.inf), sys.float_info.max,
              -sys.float_info.max]
    while len(values) < 1012:
        bits = rng.getrandbits(64)
        if (bits >> 52) & 0x7ff != 0x7ff:
            values.append(struct.unpack('<d', bits.to_bytes(8, 'little'))[0])
    return values


def mesh_response():
    vertices = [[((index*37+axis*19) % 2401-1200)/100.0 for axis in range(3)]
                for index in range(128)]
    normals = [[((index*31+axis*47) % 2001-1000)/1000.0 for axis in range(3)]
               for index in range(128)]
    uvs = [[((index*17+axis*29) % 2049)/256.0 for axis in range(2)]
           for index in range(128)]
    indices = [index % 128 for index in range(384)]
    mesh = dict(id='mesh-0', material='default', vertices=vertices, normals=normals,
                uvs=uvs, indices=indices, front_face='clockwise')
    values = [component for vectors in (vertices, normals, uvs)
              for vector in vectors for component in vector]
    body = json.dumps(dict(ok=True, result=dict(identity=IDENTITY,
        summary=dict(revision=8), meshes=[mesh])), allow_nan=False).encode('utf-8')
    return body, values, indices


def response_fixture(scenario):
    if scenario == 'response':
        values = response_samples()
        body = json.dumps(dict(ok=True, result=dict(identity=IDENTITY,
            summary=dict(revision=8), values=values)), allow_nan=False).encode('utf-8')
        return body, values
    if scenario == 'response_semantics':
        half = 5**1075
        half_digits = str(half).rjust(1075, '0')
        underflow_tie = ('0.'+half_digits).encode('ascii')
        extra = [b'1.00000000000000011102230246251565404236316680908203125',
                 b'1.00000000000000011102230246251565404236316680908203126',
                 b'1.00000000000000011102230246251565404236316680908203124',
                 b'2.4703282292062327e-324', underflow_tie,
                 b'0.'+str(half-1).rjust(1075, '0').encode('ascii'),
                 b'0.'+str(half+1).rjust(1075, '0').encode('ascii'),
                 b'-0.'+half_digits.encode('ascii'),
                 b'-0.'+str(half+1).rjust(1075, '0').encode('ascii'),
                 b'1e-400', b'-1e-400', b'1.7976931348623158e308',
                 b'1.7976931348623159e308', b'1e309']
        prefix = (
            br'{"ok":false,"ok":true,"result":{"identity":{"session_id":"precision-session",'
            br'"model_id":"precision-model","chat_id":"manual"},"summary":{"revision":8},'
            br'"values":[0,-0,9223372036854775807,-9223372036854775808,9223372036854775808,'
            br'1.0,1e0,-0.0,0.010000000000000002,0.3333333333333333,')
        suffix = (
            br'],"text":"0.010000000000000002","escaped":"\u0030.010000000000000002",'
            br'"same":0.010000000000000002,"same":"0.010000000000000002",'
            br'"key":0.010000000000000002,"\u006bey":0.015,"key":0.3333333333333333}}')
        body = prefix+b','.join(extra)+suffix
        return body, json.loads(body)['result']['values']
    if scenario == 'response_mesh':
        body, values, _indices = mesh_response()
        return body, values
    if scenario == 'response_malformed':
        return b'{"ok":true,"result":{"values":[0.010000000000000002]', []
    if scenario == 'response_depth':
        nested = 0
        for _ in range(258):
            nested = [nested]
        body = json.dumps(dict(ok=True, result=dict(identity=IDENTITY,
            summary=dict(revision=8), values=[.5, .25], padding=nested)),
            allow_nan=False).encode('utf-8')
        return body, []
    if scenario == 'response_long_number':
        return (b'{"ok":true,"result":{"identity":{"session_id":"precision-session",'
                b'"model_id":"precision-model","chat_id":"manual"},"summary":{"revision":8},'
                b'"values":[0.5,0.25],"padding":1'+b'0'*4096+b'}}'), []
    values = [.5, .25]
    body = json.dumps(dict(ok=True, result=dict(identity=IDENTITY,
        summary=dict(revision=8), values=values)), allow_nan=False).encode('utf-8')
    return body, values


def expected_packet(pairs, scenario):
    addresses = ['front/-Z', 'back/+Z', 'top/+Y', 'bottom/-Y']
    addresses.extend(f'side/{index}' for index in range(len(pairs)-4))
    faces = {face: dict(rotation=0, flip_u=False, flip_v=False, tile_m=list(pair))
             for face, pair in zip(addresses, pairs)}
    if scenario == 'rotation':
        faces['front/-Z']['rotation'] = 90
    elif scenario == 'mirror':
        faces['front/-Z']['flip_u'] = True
    operation = dict(op='material_uv', id='default', uv_mode='meter_tile', faces=faces)
    return dict(action='batch', identity=IDENTITY, expected_revision=7,
                request_id='precision-request', operations=[operation])


def project_fixture(tmp_path, pairs):
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    for path in SCRIPTS:
        target = project/path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT/path, target)
    shutil.copyfile(ROOT/'tests/godot/modeling/client_precision.gd', project/'probe.gd')
    # Register the unchanged production global class without starting an editor.
    cache = project/'.godot/global_script_class_cache.cfg'
    cache.parent.mkdir()
    cache.write_text('list=[{\n"base": &"RefCounted", "class": &"AgentServer",\n'
                     '"icon": "", "is_abstract": false, "is_tool": true,\n'
                     '"language": &"GDScript", "path": "res://editor/native/agent_server.gd"\n}]\n',
                     encoding='utf-8')
    # Do not parse source values through the native decimal parser before testing output.
    (project/'samples.bin').write_bytes(b''.join(struct.pack('<dd', *pair) for pair in pairs))
    return project


@pytest.mark.needs_live
@pytest.mark.parametrize('scenario', ['direct', 'rotation', 'mirror', 'command', 'guards',
                                      'response', 'response_semantics', 'response_malformed',
                                      'response_mesh', 'response_depth', 'response_long_number'])
def test_native_client_preserves_binary64_and_existing_transport_guards(tmp_path, scenario):
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN', '')
    if not godot or not Path(godot).is_file():
        pytest.skip('requires explicit real Godot; skip is not acceptance')
    before = {path: sha256((ROOT/path).read_bytes()).hexdigest() for path in SCRIPTS}
    pairs = samples()
    project = project_fixture(tmp_path, pairs)
    response, response_values = response_fixture(scenario)
    records = []

    class Endpoint(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers['Content-Length']))
            records.append(dict(path=self.path, headers=dict(self.headers), body=raw))
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *_args):
            pass

    server = HTTPServer(('127.0.0.1', 0), Endpoint)
    thread = Thread(target=server.serve_forever, kwargs=dict(poll_interval=.01), daemon=True)
    thread.start()
    env = dict(os.environ)
    for key in ('APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP'):
        folder = tmp_path/'runtime'/key
        folder.mkdir(parents=True, exist_ok=True)
        env[key] = str(folder)
    command = [godot, '--headless', '--path', str(project), '--script', 'res://probe.gd',
               '--', scenario, str(server.server_port)]
    try:
        result = subprocess.run(command, cwd=project, env=env, capture_output=True, timeout=35)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    log = result.stdout+result.stderr
    (tmp_path/'godot.log').write_bytes(log)
    (tmp_path/'response.json').write_bytes(response)
    (tmp_path/'command.json').write_text(json.dumps(dict(command=command,
        returncode=result.returncode, source_sha256=before), indent=2), encoding='utf-8')
    for index, record in enumerate(records):
        (tmp_path/f'request-{index}.json').write_bytes(record['body'])
    assert not thread.is_alive(), 'Owned HTTP fixture thread must stop'
    assert result.returncode == 0, log.decode('utf-8', errors='replace')
    assert f'MODELING_CLIENT_PRECISION_OK:{scenario}'.encode() in log, log
    assert b'SCRIPT ERROR' not in log and b'ERROR:' not in log, log
    assert len(records) == 1, 'Busy/route refusal must not enqueue, retry or send another request'
    record = records[0]
    assert record['path'] == '/modeling/manual'
    headers = {key.lower(): value for key, value in record['headers'].items()}
    assert headers['content-type'] == 'application/json'
    assert headers['x-agent-token'] == TOKEN
    project_name = project.resolve().as_posix().rstrip('/')
    assert headers['x-modeling-project'] == sha256(project_name.encode('utf-8')).hexdigest()
    assert 'x-graphics-project' not in headers
    payload = json.loads(record['body'])
    expected = expected_packet(pairs, scenario)
    if scenario == 'command':
        assert re.fullmatch(r'ui_[0-9a-f]{32}', payload['request_id'])
        expected['request_id'] = payload['request_id']
    assert before == {path: sha256((ROOT/path).read_bytes()).hexdigest() for path in SCRIPTS}
    assert before == {path: sha256((project/path).read_bytes()).hexdigest() for path in SCRIPTS}
    raw_incoming = (project/'incoming.bin').read_bytes()
    expected_incoming = b''.join(struct.pack('<d', float(value)) for value in response_values)
    assert raw_incoming == expected_incoming, 'Incoming binary64 bits changed'
    status = json.loads((project/'status.json').read_text(encoding='utf-8'))
    unavailable = scenario in ['response_malformed', 'response_depth', 'response_long_number']
    assert status['answer_ok'] == (not unavailable)
    if unavailable:
        assert status['answer_kind'] == 'unavailable'
    if scenario == 'response_semantics':
        assert status['semantics']['types'] == ['int']*4+['float']*20
        assert status['semantics']['same'] == '0.010000000000000002'
        assert status['semantics']['text'] == '0.010000000000000002'
        assert status['semantics']['escaped'] == '0.010000000000000002'
        assert status['semantics']['key'] == 1/3
    if scenario == 'response_mesh':
        _, _, indices = mesh_response()
        assert len(response_values) == 1024
        assert status['semantics']['types'] == ['float']*1024
        assert status['semantics']['mesh_index_types'] == ['int']*len(indices)
    # Python's parsed values, not visually similar decimal text, are the oracle.
    assert payload == expected, 'Actual wire packet changed a received binary64 value'
