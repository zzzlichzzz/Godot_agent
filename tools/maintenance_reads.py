"""Compare the same synthetic project over source and installed MCP stdio."""
from contextlib import ExitStack, closing
import configparser
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch


CORPUS = 'ef4dae003751c38ab9536b1491d2a4c8986f5c1b5b89ce914f1307975a88a2e2'
NARROW = dict(query='move_and_slide()', context_lines=0, only_exts=['.gd'],
              include_rel_prefixes=['scripts/player/'])
QUERIES = {
    'narrow': ('search', dict(NARROW, format='full')),
    'broad': ('search', dict(NARROW, format='full', include_rel_prefixes=['scripts/'])),
    'page': ('search', dict(NARROW, format='full', max_results=1, offset=2)),
    'ask': ('ask', dict(query='move_and_slide', budget_chars=2000)),
    'compact': ('search', NARROW),
}


def fixture(game):
    game.mkdir()
    (game/'project.godot').write_bytes(b'config_version=5\n[application]\nconfig/name="Read probe"\n')
    for i in range(84):
        area = 'player' if i < 4 else 'zones'
        file = game/f'scripts/{area}/group{i:02d}/logic{i:02d}.gd'
        file.parent.mkdir(parents=True)
        method = 'move_and_slide()' if i < 4 else 'pass'
        file.write_bytes((f'extends CharacterBody3D\nfunc physics_{i:02d}():\n\t{method}\n' + '# data\n' * 120).encode())
    for i in range(80):
        folder = game/f'assets/group{i:02d}'
        folder.mkdir(parents=True)
        (folder/'notes.bin').write_bytes(b'\0')
    return game/'scripts/player/group00/logic00.gd'


def digest(game):
    result = hashlib.sha256()
    for path in sorted(game.rglob('*')):
        result.update(path.relative_to(game).as_posix().encode() + b'\0')
        if path.is_file():
            result.update(hashlib.sha256(path.read_bytes()).digest())
    return result.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_reply(key, reply, original):
    require(reply['isError'] is False, 'failed MCP call: ' + key)
    text = reply['content'][0]['text']
    expected = [f'logic{i:02d}.gd' for i in range(0 if original else 1, 4)]
    if key == 'compact':
        valid = text.count(NARROW['query']) == len(expected)
    else:
        packet = json.loads(text)
        require(packet['ok'] is True, 'failed MCP result: ' + key)
        value = packet['result']
        if key == 'ask':
            valid = isinstance(value, str) and ('logic00.gd' in value) == original and 'logic01.gd' in value
        else:
            paths = [row['path'].split('/')[-1] for row in value['matches']]
            valid = paths == (expected[2:3] if key == 'page' else expected)
    require(valid, 'incorrect or stale MCP reply: ' + key)


def stages(file, repeats):
    original = file.read_bytes()
    stamp = file.stat().st_mtime_ns
    yield 'cold', True
    for _ in range(repeats):
        yield 'repeat', True
    file.write_bytes(original.replace(b'move_and_slide()', b'move_and_glide()'))
    os.utime(file, ns=(stamp, stamp))
    require(file.read_bytes() != original and file.stat().st_size == len(original)
            and file.stat().st_mtime_ns == stamp, 'cannot reproduce same timestamp')
    yield 'same_stamp', False
    file.unlink()
    yield 'removed', False
    file.write_bytes(original)
    os.utime(file, ns=(stamp, stamp))
    yield 'restored', True


def connect(stack, project, work, executable):
    from tests.py.live.test_scene_plan_plugins import Stdio
    work.mkdir()
    names = ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TMP', 'TEMP', 'TMPDIR',
             'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'GODOT_AGENT_CONFIG_DIR')
    with patch.dict(os.environ, dict.fromkeys(names, str(work))):
        os.environ.pop('GODOT_AGENT_MCP_EDITOR_STATE', None)
        client = Stdio(project, work/'state', work/'mcp.log', executable)
    return stack.enter_context(closing(client))


def compare(work, executable, repeats=1):
    require(1 <= repeats <= 100, 'expected 1..100 repeats')
    require(executable.is_file() and Path(os.getenv('GODOT_AGENT_GODOT_BIN', '')).is_file(),
            'set GODOT_AGENT_GODOT_BIN and install the native server')
    binary = hashlib.sha256(executable.read_bytes()).hexdigest()
    project = work/'game'
    file = fixture(project)
    config = configparser.ConfigParser()
    config.read(Path(__file__).resolve().parents[1]/'plugin.cfg', encoding='utf-8')
    version = config['plugin']['version'].strip('"')
    names = ('source', 'installed')
    initial, elapsed = {}, {name: {key: [] for key in QUERIES} for name in names}
    with ExitStack() as stack:
        clients = {name: connect(stack, project, work/name, exe)
                   for name, exe in zip(names, (None, executable))}
        identities = [c.rpc('initialize', protocolVersion='2025-11-25')['serverInfo'] for c in clients.values()]
        tools = [sorted(t['name'] for t in c.rpc('tools/list')['tools']) for c in clients.values()]
        require(identities[0] == identities[1] and identities[0]['version'] == version and
                tools[0] == tools[1] and {'search','ask','tree','read','functions'} <= set(tools[0]),
                'server identity or tools differ')
        for i, (stage, original) in enumerate(stages(file, repeats)):
            before = digest(project)
            require((before == CORPUS) == original, 'unexpected fixture bytes: ' + stage)
            for key, (tool, args) in QUERIES.items():
                replies = []
                for name in names[::(-1 if i % 2 else 1)]:
                    start = perf_counter_ns()
                    reply = clients[name].rpc('tools/call', name=tool, arguments=args)
                    if stage in ('cold', 'repeat'):
                        elapsed[name][key].append((perf_counter_ns() - start) / 1e6)
                    check_reply(key, reply, original)
                    replies.append(reply)
                    folder = work/name
                    require(not any(folder.glob('godot-agent-view-*')) and
                            not any(folder.glob('godot-agent-index-*/*')), 'snapshot was retained')
                    require(digest(project) == before, 'MCP changed the fixture')
                require(replies[0] == replies[1], f'different replies: {stage}/{key}')
                if original:
                    require(initial.setdefault(key, replies[0]) == replies[0], 'changed answer: ' + key)
    for name, client in clients.items():
        require(client.process.returncode == 0 and not any((work/name).glob('godot-agent-index-*')),
                'MCP shutdown or index cleanup failed')
    require(digest(project) == CORPUS and hashlib.sha256(executable.read_bytes()).hexdigest() == binary,
            'fixture or server changed')
    return dict(corpus=CORPUS, server_sha256=binary, version=version, tools=len(tools[0]),
                comparisons=len(QUERIES)*(repeats+4), repeats=repeats,
                ms={name: {key: dict(first=round(values[0], 3), median=round(median(values[1:]), 3))
                           for key, values in timings.items()} for name, timings in elapsed.items()})


def installed():
    require(sys.platform in ('win32', 'linux'), 'expected native Windows or Linux')
    return Path(__file__).resolve().parents[1]/'python/dist'/('godot_agent_server.exe' if sys.platform == 'win32'
                                                            else 'godot_agent_server')


if __name__ == '__main__':
    import argparse
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=9)
    with TemporaryDirectory(prefix='agent-mcp-') as temp:
        print(json.dumps(compare(Path(temp), installed(), parser.parse_args().repeats), indent=2))
