"""User-visible results, per-call metrics and traversal budgets for navigation."""
import json

import pytest

from python.channels.mcp.server import McpServer
from python.kernel.paths import PathPolicy
from python.kernel.schema import validate
from python.modules.project_text.search import app
from python.modules.project_text.search.tools import SEARCH
from python.runtime.bootstrap import build_agent
from python.runtime.context import ModuleContext
from python.substrate.fs.godot_io import GodotFiles
from python.substrate.fs.memory_fs import MemoryFileSystem


@pytest.fixture
def game(tmp_path):
    project = tmp_path / 'game'
    for name, text in {
        'project.godot': 'config_version=5',
        'scripts/player/main.gd': '# HIT\nfunc walk():\n\tmove() # HIT\n\tmove() # HIT\n\tpass\nfunc jump():\n\tpass # HIT\n',
        'scripts/player/movement/run.gd': '## note\n@rpc\nfunc run():\n\tpass # HIT\n\nstatic func other(): pass\n',
        'scripts/player/Player.cs': 'class Player {} // HIT',
        'res/scripts/player/root.gd': 'pass',
        'scripts/player_old/old.gd': 'pass',
        'addons/forbidden/other.gd': '# HIT',
        '.agent_history/old.gd': '# HIT',
    }.items():
        file = project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.replace('\n', '\r\n').encode('utf-8-sig'))
    return build_agent(project, 'test', state_dir=tmp_path / 'state')


def rpc(server, method, **params):
    return server.handle(dict(jsonrpc='2.0', id=7, method=method, params=params))['result']


def view(server, tool='search', **args):
    reply = rpc(server, 'tools/call', name=tool, arguments=args)
    assert not reply['isError'], reply
    return reply, reply['content'][0]['text']


class AskAgent:
    def __init__(self, result):
        self.result = result
        self.received = None

    def tools(self):
        return [{'name': name} for name in ('ask', 'functions', 'read', 'search', 'tree')]

    def call(self, name, arguments):
        assert name == 'ask'
        self.received = dict(arguments)
        return {'ok': True, 'result': self.result}


def call_ask(agent, **arguments):
    reply = McpServer(agent).handle(dict(jsonrpc='2.0', id=7, method='tools/call',
        params={'name': 'ask', 'arguments': arguments}))['result']
    assert not reply['isError']
    return json.loads(reply['content'][0]['text'])['result']


def test_ask_followup_uses_public_tool_names_and_preserves_answer_body():
    body = 'Librarian answer stays unchanged.'
    result = body + ('\nNext: function definitions: call functions; exact text searches: call search_project; '
                     'read files with read_function and read_file; ask_librarian for descriptions. '
                     'Line numbers are 1-based.')
    agent = AskAgent(result)
    arguments = {'query': 'user query as written', 'budget_chars': 800}

    adapted = call_ask(agent, **arguments)

    assert agent.received == arguments
    assert adapted.startswith(body + '\nNext: ')
    for public in ('functions', 'search', 'read', 'tree', 'ask'):
        assert public in adapted
    for internal in ('search_project', 'read_function', 'read_file', 'ask_librarian'):
        assert internal not in adapted


def test_ask_no_match_preserves_query_and_obeys_minimum_budget():
    query = 'a distinctive user phrase'
    no_match = (f'[Librarian]: nothing in the project index matches «{query}». Try other English terms '
                '(synonyms), or search_project for literal text, or list_files for a directory tree. '
                'Similar identifiers that DO exist in the project index: existing_name (score=0.91).')
    agent = AskAgent(no_match)

    adapted = call_ask(agent, query=query, budget_chars=400)

    assert agent.received == {'query': query, 'budget_chars': 400}
    assert query in adapted and len(adapted) <= 400
    assert 'search_project' not in adapted and 'list_files' not in adapted
    assert all(name in adapted for name in ('search', 'tree', 'ask'))
    assert 'existing_name' in adapted

    long_query = 'literal phrase ' + 'x' * 2000
    agent.result = (f'[Librarian]: nothing in the project index matches «{long_query}». Try other English terms '
                    '(synonyms), or search_project for literal text, or list_files for a directory tree.')
    adapted = call_ask(agent, query=long_query, budget_chars=400)
    assert agent.received == {'query': long_query, 'budget_chars': 400}
    assert len(adapted) <= 400 and adapted.startswith('[Librarian]: nothing in the project index matches «')
    assert '…». Try other English terms' in adapted


PLAYER = 'scripts/player/'
QUERY = dict(query='HIT', include_rel_prefixes=[PLAYER], only_exts=['.gd'], context_lines=0)


@pytest.mark.parametrize('limits', [{}, {'max_depth': 0}, {'max_entries': 1}, {'only_exts': ['.cs']}])
def test_tree_forms_preserve_paths_order_depth_and_limits(game, limits):
    options = dict(dict(max_depth=3, only_exts=['.gd']), **limits)
    expected = game.call('tree', dict(options, subdir='res://' + PLAYER))
    assert expected['ok'] and expected['result']['path'] == 'res://scripts/player'
    for prefix in ('', 'res://', 'res//', './'):
        for suffix in (PLAYER, PLAYER.rstrip('/'), 'scripts\\player'):
            assert game.call('tree', dict(options, subdir=prefix + suffix)) == expected
    for root in ('', '.', './', 'res//'):
        assert game.call('tree', {'subdir': root}) == game.call('tree', {})
    real = game.call('tree', {'subdir': 'res/' + PLAYER})
    assert real['result']['children'][0]['path'] == 'res://res/scripts/player/root.gd'
    assert real == game.call('tree', {'subdir': 'res://res/' + PLAYER})
    assert game.call('tree', {'subdir': 'scripts/missing'})['kind'] == 'not_found'


@pytest.mark.parametrize('version', ['2025-06-18', '2025-11-25'])
def test_compact_default_and_explicit_full_machine_results(game, version):
    server = McpServer(game)
    init = rpc(server, 'initialize', protocolVersion=version, capabilities={})
    assert init['protocolVersion'] == version
    reply, text = view(server, **QUERY)
    assert text.count('res://') == 2 and text.count('HIT') == 5
    assert text.count('main.gd') == 1 and '3: \tmove() # HIT' in text and 'walk' in text and 'jump' in text
    assert reply == {'isError': False, 'content': [{'type': 'text', 'text': text}]}
    assert 'format=full' in init['instructions'] and 'structuredContent' not in init['instructions']
    detailed = dict(QUERY, include_function=True)
    assert json.loads(view(server, **detailed, format='full')[1]) == game.call('search', detailed)
    full, raw = view(server, **QUERY, format='full')
    assert json.loads(raw) == game.call('search', QUERY) and 'structuredContent' not in full
    brief, plain = view(server, **QUERY, format='compact')
    assert (reply, text) == (brief, plain)
    # Changing protocol resets the connection's default, including after a malformed version.
    for version in ('2024-11-05', 'unknown', None, []):
        assert rpc(server, 'initialize', protocolVersion=version)['protocolVersion'] == '2024-11-05'
        assert view(server, **QUERY) == (full, raw)
        assert view(server, **QUERY, format='compact') == (brief, plain)


def test_default_search_keeps_pagination_metrics_and_explicit_options(game):
    server = McpServer(game)
    rpc(server, 'initialize', protocolVersion='2025-11-25')
    query = dict(QUERY, max_results=2, include_function=False)
    for offset in (0, 2, 5):
        args = dict(query, offset=offset)
        reply, text = view(server, **args)
        assert (reply, text) == view(server, **args, format='compact')
        assert 'structuredContent' not in reply and 'metrics:' not in text and '[walk]' not in text
        assert 'next_offset=' in text
    assert text == 'No matches\ntruncated=false next_offset=null'
    reply, text = view(server, **query, offset=0, metrics=True)
    assert 'structuredContent' not in reply and text.count('metrics: ') == 1
    assert json.loads(text.split('metrics: ')[1])['matches'] == 5


def test_overlapping_windows_clipping_and_pages(game):
    server = McpServer(game)
    rpc(server, 'initialize', protocolVersion='2025-06-18')
    query = dict(QUERY, context_lines=2, offset=0, max_results=2)
    reply = rpc(server, 'tools/call', name='search', arguments=query)
    assert 'format' not in query
    explicit, page = view(server, **query, format='compact')
    assert reply == explicit
    assert page.count('main.gd') == 1 and all(page.count(str(i) + ': ') == 1 for i in range(1, 8))
    assert 'walk' in page and 'jump' in page and 'next_offset=2' in page and 'truncated' in page
    _, page = view(server, **dict(query, offset=2))
    assert 'main.gd' not in page and 'run.gd' in page and 'next_offset=null' in page
    _, page = view(server, **dict(query, offset=3))
    assert 'No matches' in page and 'next_offset=null' in page
    _, page = view(server, **dict(query, snippet_chars=64, include_function=False))
    assert '…' in page and '3: \tmove() # HIT' in page
    assert '5: \tpass' in page and page.count('5: ') == 1 and '[walk]' not in page
    assert 'truncated' in view(server, **QUERY, format='compact', max_results=1)[1]


@pytest.mark.parametrize('version', ['2025-06-18', '2025-11-25'])
def test_functions_code_order_missing_and_list_fallback(game, version):
    server = McpServer(game)
    path = PLAYER + 'movement/run.gd'
    args = dict(path=path, names=['other', 'run'])
    expected = game.call('functions', args)
    assert json.loads(view(server, 'functions', **args)[1]) == expected
    code = 'static func other(): pass\n\n## note\n@rpc\nfunc run():\n\tpass # HIT'
    explicit = view(server, 'functions', **args, format='code')
    assert explicit[1] == code
    rpc(server, 'initialize', protocolVersion=version)
    reply, text = view(server, 'functions', **args)
    assert (reply, text) == explicit
    assert reply == {'isError': False, 'content': [{'type': 'text', 'text': code}]}
    assert json.loads(view(server, 'functions', **args, format='full')[1]) == expected
    for names in ([], ['missing'], ['run', 'missing']):
        query = dict(path=path, names=names)
        for extra in ({}, {'format': 'code'}):
            assert json.loads(view(server, 'functions', **query, **extra)[1]) == game.call('functions', query)
    listing = view(server, 'functions', path=path)
    assert listing == view(server, 'functions', path=path, format='code')
    assert json.loads(listing[1])['result']['names'] == ['run', 'other']
    rpc(server, 'initialize', protocolVersion='2024-11-05')
    assert json.loads(view(server, 'functions', **args)[1]) == expected
    assert view(server, 'functions', **args, format='code') == explicit


@pytest.mark.parametrize('tool,args', [('search', dict(QUERY, metrics=1)), ('search', dict(QUERY, format='code')),
    ('search', dict(QUERY, include_function='yes')), ('search', dict(QUERY, format=None)),
    ('functions', dict(path='addons/forbidden/other.gd', names=['f'])),
    ('functions', dict(format='compact', path='x.gd')),
    ('functions', dict(format='code', path='addons/forbidden/other.gd', names=['f']))])
def test_errors_are_always_json(game, tool, args):
    server = McpServer(game)
    rpc(server, 'initialize', protocolVersion='2025-11-25')
    reply = rpc(server, 'tools/call', name=tool, arguments=args)
    assert reply['isError'] and 'structuredContent' not in reply
    payload = json.loads(reply['content'][0]['text'])
    assert not payload['ok'] and payload['kind'] in ('denied', 'invalid_input')


def test_metrics_exact_before_grouping_offset_and_quota(game, tmp_path):
    query = dict(QUERY, offset=1, max_results=1, context_lines=2)
    expected = game.call('search', query)['result']
    assert 'metrics' not in expected and expected['next_offset'] == 2
    result = game.call('search', dict(query, metrics=True))['result']
    assert not validate(result, SEARCH.result)
    data = result.pop('metrics')
    assert result == expected and data['matches'] == 5 and data['files_matched'] == data['files_scanned'] == 2
    assert set(data) == {'elapsed_ms', 'enumerate_ms', 'read_ms', 'match_ms', 'prepare_ms',
                         'files_scanned', 'files_matched', 'matches'}
    assert all(type(v) in (int, float) and v >= 0 for v in data.values())
    assert data['elapsed_ms'] + 0.01 >= sum(data[key] for key in ('enumerate_ms','read_ms','match_ms','prepare_ms'))
    (tmp_path / 'game' / PLAYER / 'main.gd').write_bytes(b'# changed')
    query.update(metrics=True)
    assert game.call('search', query)['result']['metrics']['matches'] == 1
    assert game.call('search', dict(query, query=' '))['result']['metrics']['files_scanned'] == 0
    assert 'files_scanned' in view(McpServer(game), **query, format='compact')[1]


def test_filter_before_recursive_godot_operations(tmp_path, monkeypatch):
    # Exercise the production walker's ordering and pruning without a timing threshold.
    fs = GodotFiles(tmp_path)
    ops = []
    def operation(op, rel='', **fields):
        ops.append((op, rel))
        folders = {'': ['scripts', 'addons', '.godot', 'art'], 'scripts': ['player', 'player_old'],
                   'scripts/player': ['ignore', 'node_modules', '.hidden']}
        if op == 'list':
            children = [(name, True) for name in folders.get(rel, [])]
            if rel == 'scripts/player':
                children += [('a.gd', False), ('b.cs', False)]
            return children, len(children), False
        assert op == 'read'
        return b'HIT'  # _op returns the validated bytes, not the wire envelope.
    monkeypatch.setattr(fs, '_op', operation)
    ctx = ModuleContext('cli', ports={'fs': fs}, path_policy=PathPolicy(tmp_path))
    args = dict(QUERY, include_rel_prefixes=[PLAYER, PLAYER+'ignore', 'res://scripts/player'],
                exclude_rel_prefixes=[PLAYER+'ignore/'])
    assert app.call('search', args, ctx)['matches'][0]['path'] == 'res://scripts/player/a.gd'
    assert ops == [('list',''), ('list','scripts'), ('list','scripts/player'), ('read','scripts/player/a.gd')]
    ops.clear()
    assert app.call('search', dict(args, only_exts=[]), ctx)['matches'] == [] and not ops


def test_pruning_allows_only_the_named_self_edit_subtree(tmp_path):
    agent = 'addons/group/agent'
    files = {path: 'HIT' for path in [agent + '/a.py', 'addons/group/other/b.py', '.agent_history/n.gd']}
    policy = PathPolicy(tmp_path, allow_self_edit=True, agent_dir=tmp_path / agent)
    ctx = ModuleContext('test', ports={'fs': MemoryFileSystem(files)}, path_policy=policy)
    rows = app.call('search', {'query': 'HIT'}, ctx)['matches']
    assert [row['path'] for row in rows] == ['res://' + agent + '/a.py']


def test_enclosing_function_comes_from_each_real_gdscript_hit(game, tmp_path):
    text = '''# func false_name(): HIT
var note = """
func fake():
    HIT
"""
static func first(
        value: String = "HIT"
) -> void:
    # HIT
    print("HIT")
# HIT
func second(): pass # HIT
var top = "HIT"
class Inner:
    func third():
        var data = """
func still_not_a_function(): HIT
"""
        print(data) # HIT
    const END = "HIT"
'''
    folder = tmp_path / 'game/functions'
    folder.mkdir()
    (folder / 'source.gd').write_bytes(text.encode('utf-8-sig'))
    (folder / 'other.cs').write_bytes(b'func invented():\n    HIT')
    opts = dict(query='HIT', include_function=True, include_rel_prefixes=['functions'])
    rows = game.call('search', dict(opts, context_lines=0))['result']['matches']
    assert [(r['line'], r.get('function')) for r in rows] == [
        (2, None), (1, None), (4, None), (7, 'first'), (9, 'first'), (10, 'first'),
        (11, None), (12, 'second'), (13, None), (17, 'third'), (19, 'third'), (20, None)]
    grouped = game.call('search', dict(opts, context_lines=3))['result']
    assert not validate(grouped, SEARCH.result)
    hits = [hit for row in grouped['matches'] for hit in [row, *row.get('other_hits', [])]]
    assert [(r['line'], r.get('function')) for r in hits] == [(r['line'], r.get('function')) for r in rows]
