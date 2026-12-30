"""Search previews keep evidence on long lines as well as in capped snippets."""
import pytest

from python.runtime.bootstrap import build_agent


def search_project(tmp_path, text):
    root = tmp_path / 'long'
    root.mkdir()
    (root / 'project.godot').write_bytes(b'config_version=5\n')
    (root / 'long.gd').write_bytes(text.encode('utf8'))
    agent = build_agent(root, 'test', state_dir=tmp_path / 'state')

    def search(**args):
        reply = agent.call('search', dict(query='AFTER_LIMIT', context_lines=1) | args)
        assert reply['ok'], reply
        return reply['result']
    return search


@pytest.mark.parametrize('prefix', [289, 290, 300, 350])
def test_default_window_moves_only_when_the_hit_would_be_cut(tmp_path, prefix):
    line = 'x' * prefix + 'AFTER_LIMIT' + 'z' * 350 + 'AFTER_LIMIT'
    search = search_project(tmp_path, 'extends Node\n' + line + '\n# next\n')
    row, = search()['matches']
    before, middle, after = row['snippet'].splitlines()
    assert (before, after) == ('1: extends Node', '3: # next')
    assert (row['path'], row['line']) == ('res://long.gd', 2)
    note = f' [строка обрезана, всего {len(line)} символов]'
    if prefix == 289:  # Ends exactly at column 300: the original prefix is sufficient.
        assert middle == '2: ' + line[:300] + '…' + note
    else:
        assert middle == '2: …' + 'x' * 143 + 'AFTER_LIMIT' + 'z' * 144 + '…' + note


def test_default_unicode_group_and_pages_preserve_original_text(tmp_path):
    line = 'İ' * 350 + 'Прыжок 🐾' + 'я' * 320
    text = '\r\n'.join(['# prev', line, line, '# between', line, '# next'])
    search = search_project(tmp_path, text)
    query = dict(query='ПРЫЖОК 🐾', case_insensitive=True, offset=0)
    rows = search(**query)['matches']
    assert [row['line'] for row in rows] == [2, 5]
    window = '…' + line[205:503] + '… [строка обрезана, всего 678 символов]'
    assert rows[0]['snippet'].splitlines() == ['1: # prev', '2: ' + window, '3: ' + window, '4: # between']
    assert rows[1]['snippet'].splitlines() == ['4: # between', '5: ' + window, '6: # next']
    first = search(**query, max_results=1)
    assert first['next_offset'] == 1 and first['truncated']
    last = search(**(query | dict(max_results=1, offset=first['next_offset'])))
    assert first['matches'] + last['matches'] == rows
    assert last['next_offset'] is None and not last['truncated']
    assert not search(query='ПРЫЖОК 🐾')['matches']


def test_default_window_can_fit_a_whole_300_character_hit(tmp_path):
    key = 'a' * 300
    line = 'b' * 350 + key + 'c' * 350
    search = search_project(tmp_path, line)
    row, = search(query=key, context_lines=0)['matches']
    assert row['snippet'] == f'1: {key} [строка обрезана, всего 1000 символов]'


def test_clipping_keeps_first_hit_and_real_page_boundaries(tmp_path):
    root = tmp_path / 'project'
    (root / 'src').mkdir(parents=True)
    (root / 'project.godot').write_text('config_version=5\n', 'utf8')
    source = 'x'*210+'\nsignal Collected()\n\n\n\n'+'İ'*350+' Collected() '+'z'*100
    (root / 'src/sample.gd').write_text(source, 'utf8')
    (root / 'notes.md').write_text('Collected()\n', 'utf8')
    agent = build_agent(root, 'test', state_dir=tmp_path/'state')
    def search(**args):
        reply = agent.call('search', dict(query='COLLECTED()', case_insensitive=True,
            snippet_chars=120, offset=0, context_lines=1) | args)
        assert reply['ok'], reply
        return reply['result']
    assert len(search()['matches']) == 3
    assert [r['path'] for r in search(exclude_rel_prefixes=['src/'])['matches']] == ['res://notes.md']
    rows = search(include_rel_prefixes=['src'])['matches']
    assert [r['line'] for r in rows] == [2, 6]
    for row in rows:
        assert len(row['snippet']) <= 120
        assert 'Collected()' in next(s for s in row['snippet'].splitlines() if s.startswith(f"{row['line']}: "))
    first = search(include_rel_prefixes=['src'], max_results=1)
    last = search(include_rel_prefixes=['src'], max_results=1, offset=first['next_offset'])
    assert first['matches'] + last['matches'] == rows and last['next_offset'] is None
    long_line = search(query='İİ Collected()', snippet_chars=16000)['matches'][0]['snippet']
    assert 'İİ Collected()' in long_line and len(long_line) <= 303
