"""Actual child-process MCP stdio, exact native approval and durable staged pixels."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from python.formats.png import decode
from python.modules.graphics.editor.domain.raster import composite
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.integration.test_graphics_publication import invoke
from tests.py.integration.test_graphics_turn import actions

ROOT = Path(__file__).resolve().parents[3]


class Stdio:
    def __init__(self, project, state, log, executable=None):
        self.log = log.open('w', encoding='utf-8')
        command = [str(executable), '--mcp'] if executable else [sys.executable, '-m', 'python.channels.mcp.stdio']
        self.process = subprocess.Popen([*command,
            '--project', str(project), '--state', str(state)], cwd=ROOT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8'),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, encoding='utf-8')
        self.lines = queue.Queue(); self.sequence = 0
        self.reader = threading.Thread(target=lambda: [self.lines.put(line) for line in self.process.stdout], daemon=True)
        self.reader.start()

    def rpc(self, method, **params):
        self.sequence += 1
        self.process.stdin.write(json.dumps(dict(jsonrpc='2.0', id=self.sequence, method=method, params=params))+'\n')
        self.process.stdin.flush()
        response = json.loads(self.lines.get(timeout=30))
        assert response['id'] == self.sequence and 'result' in response, response
        return response['result']

    def resource(self):
        response = self.rpc('resources/read', uri='godot-agent://graphics/connection')
        return json.loads(response['contents'][0]['text'])

    def close(self):
        self.process.stdin.close()
        try: self.process.wait(timeout=10)
        except subprocess.TimeoutExpired: self.process.kill(); self.process.wait(timeout=10)
        self.reader.join(timeout=5); self.process.stdout.close(); self.log.close()


def test_actual_stdio_stages_png_one_undo_and_connection_cleanup(tmp_path):
    run_stdio_acceptance(tmp_path)


def test_actual_stdio_advances_after_brief_native_read(tmp_path):
    run_stdio_acceptance(tmp_path, contend_on_advance=True)


def test_actual_stdio_checkerboard_does_not_enter_the_artwork(tmp_path):
    run_stdio_acceptance(tmp_path, checkerboard_preview=True)


@contextmanager
def brief_native_read(store):
    held, release = threading.Event(), threading.Event()
    def read():
        with store.locked():
            store.ids(); held.set()
            assert release.wait(10), 'Owned reader was not released'
    with ThreadPoolExecutor(max_workers=1) as pool:
        owner = pool.submit(read); timer = None
        try:
            assert held.wait(5), 'Owned native read did not acquire its lease'
            timer = threading.Timer(.2, release.set); timer.start()
            yield
        finally:
            release.set()
            if timer: timer.cancel()
            owner.result(timeout=5)


def run_stdio_acceptance(tmp_path, executable=None, *, contend_on_advance=False, checkerboard_preview=False):
    project = tmp_path/'project'; project.mkdir(); (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'cli', state_dir=str(tmp_path/'state'))
    agent = build_agent(str(project), 'cli', ports=ports)
    identity = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='Stdio', width=4, height=4)['identity']
    client = Stdio(tmp_path/'project', tmp_path/'state', tmp_path/'mcp.log', executable)
    try:
        client.rpc('initialize', clientInfo=dict(name='Isolated stdio acceptance', version='1'))
        tools = client.rpc('tools/list')['tools']
        assert {'graphics_skill', 'graphics_ai', 'graphics_workspace'} <= {item['name'] for item in tools}
        resource = client.resource(); assert resource['consent'] == 'not_requested'
        connection = resource['connection_id']
        grant = invoke(agent, ports, action='mcp_prepare', identity=identity, expected_revision=0,
            request_id='approve', connection_id=connection)
        invoke(agent, ports, action='mcp_decision', identity=identity, connection_id=connection,
            ticket_id=grant['scope']['ticket_id'], approved=True)
        approved = client.resource()
        assert approved['consent'] == 'approved' and approved['remaining_commands'] == 32
        scope = approved['scope']; context = scope['context']
        assert context['identity'] == identity
        assert (context['width'], context['height'], context['revision']) == (4, 4, 0)
        png_count = 0; contended = False; presented = False
        for command in actions(identity):
            args = dict(command); tool = args.pop('action')
            if tool == 'graphics_ai': args['draft_id'] = scope['draft_id']
            show_checks = checkerboard_preview and args.get('command') == 'draft_preview' and not presented
            if show_checks: args['query'] = dict(args['query'], background='checkerboard')
            pause = contend_on_advance and args.get('command') == 'draft_advance' and not contended
            with brief_native_read(ports['graphics_store']) if pause else nullcontext():
                reply = client.rpc('tools/call', name=tool, arguments=args)
            contended = contended or pause
            assert not reply.get('isError'), reply
            if args.get('command') == 'draft_offer':
                text = next(item['text'] for item in reply['content'] if item['type'] == 'text')
                result = json.loads(text)['result']
                assert result['status'] == 'accepted' and result['applied'] is True
                assert result['working_revision'] == 1
            if show_checks:
                text = next(item['text'] for item in reply['content'] if item['type'] == 'text')
                result = json.loads(text)['result']
                assert result['image_background'] == 'checkerboard'
                assert [0, 0, 0, 0] in result['palette']
            for content in reply['content']:
                if content['type'] == 'image':
                    width, height, pixels = decode(b64decode(content['data']))
                    assert (width, height) == (4, 4) and len(pixels) == 64
                    if show_checks:
                        assert set(pixels[3::4]) == {255} and pixels[:4] == bytes([232, 232, 232, 255])
                        assert pixels[20:24] == bytes([0, 0, 0, 255])
                        presented = True
                    if png_count == 4:
                        assert pixels[:4] == bytes(4) and set(pixels[3::4]) == {0, 255}
                    png_count += 1
        assert png_count == 5
        assert contended == contend_on_advance
        assert presented == checkerboard_preview
        current = invoke(agent, ports, action='state', identity=identity)
        assert current['revision'] == 1 and current['can_undo']
        assert len(ports['graphics_store'].load(identity['document_id'])['session']['undo']) == 1
        raw = composite(ports['graphics_store'].load(identity['document_id'])['session']['document'])
        assert sum(alpha == 255 for alpha in raw[3::4]) == 4
        assert raw[:4] == bytes(4) and set(raw[3::4]) == {0, 255}
        assert client.resource()['consent'] == 'applied'
        invoke(agent, ports, action='undo', identity=identity, expected_revision=1, request_id='undo')
        assert set(p.name for p in (tmp_path/'project').iterdir()) == {'project.godot'}
    finally: client.close()
    assert not ports['graphics_links'].live(connection)
