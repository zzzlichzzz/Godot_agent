"""Late matches through both MCP views and a real server on a disposable project."""
import pytest

from tests.py.live.test_mcp_feedback import mcp, ok, physical


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
def test_late_match_with_neighbours_and_exact_read(mcp):
    client, project = mcp
    line = 'var text = "' + 'x' * 350 + 'AFTER_LIMIT"'
    (project / 'long.gd').write_bytes(f'extends Node\n{line}\n# next\n'.encode())
    before = physical(project)
    init = client.rpc('initialize', protocolVersion='2025-11-25', capabilities={})
    assert init['protocolVersion'] == '2025-11-25'
    query = dict(query='AFTER_LIMIT', context_lines=1)
    compact = client.rpc('tools/call', name='search', arguments=query)
    assert compact == client.rpc('tools/call', name='search', arguments=dict(query, format='compact'))
    full = ok(client, 'search', **query, format='full')
    row, = full['matches']
    assert (row['path'], row['line'], full['truncated']) == ('res://long.gd', 2, False)
    assert not compact['isError'] and compact['content'][0]['text'] == 'res://long.gd:\n' + row['snippet']
    prev, match, following = row['snippet'].splitlines()
    assert (prev, following) == ('1: extends Node', '3: # next')
    assert match.startswith('2: …') and 'AFTER_LIMIT"' in match and '374 символов' in match
    short, = ok(client, 'search', **query, format='full', snippet_chars=150)['matches']
    assert len(short['snippet']) <= 150 and 'AFTER_LIMIT"' in short['snippet']
    assert ok(client, 'read', path=row['path'], start_line=2, end_line=2)['content'] == line + '\n'
    assert physical(project) == before
