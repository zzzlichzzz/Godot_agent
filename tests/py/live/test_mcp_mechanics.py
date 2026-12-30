"""Compare the same pre-labelled questions, declarations and line evidence over MCP."""
import hashlib
import json
from pathlib import Path
import re

import pytest

from .test_mcp_feedback import mcp, ok, physical


CORPUS = Path(__file__).resolve().parents[3] / 'fixtures/corpus/context/mechanics'
pytestmark = pytest.mark.needs_live


def evidence(answer, files):
    entries = []
    source = None
    seen = set()
    for line in answer.splitlines():
        if line.startswith('res://'):
            assert source is None or start in seen
            match = re.fullmatch(r'res://([^:]+):(\d+) (\w+)', line)
            assert match, line
            path, start, name = match.groups()
            assert not path.startswith('addons/')
            source, start = files[path].splitlines(), int(start)
            assert 1 <= start <= len(source) and re.search(r'\b' + name + r'\s*\(', source[start-1])
            # Both projects have top-level GDScript functions and one C# class per file.
            indent = len(source[start-1]) - len(source[start-1].lstrip())
            stop = next((n for n, row in enumerate(source[start:], start+1)
                         if row.strip() and len(row) - len(row.lstrip()) <= indent), len(source)+1)
            seen = set()
            entries.append(line)
        elif line.startswith('  L'):
            match = re.fullmatch(r'  L(\d+): (.+)', line)
            assert source and match, line
            n = int(match[1])
            assert start <= n < stop and n not in seen and source[n-1].strip() == match[2]
            seen.add(n)
        else:
            assert 'res://' not in line, line
    assert source is None or start in seen
    return entries


@pytest.mark.parametrize('feedback_executable', [False, True], indirect=True, ids=['source', 'installed-exe'])
@pytest.mark.parametrize('project,sha,counts,allowed_misses', [
    ('queries', '2573e126be46ef9eaeb495238c37db604eb0c41beadc6544cc71ec9eab8abadc', (20, 6), 1),
    ('second_project', 'a22d710f46a25534d0bb213d8847e5fdab23563a4a94518a7eb7a77bed7fe18a', (10, 4), 0),
], ids=['main', 'second'])
def test_bilingual_ranking_and_missing_mechanics(mcp, project, sha, counts, allowed_misses):
    raw = (CORPUS / (project + '.json')).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha
    data = json.loads(raw)
    client, root = mcp
    for path, text in data['files'].items():
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(text.replace('\n', '\r\n').encode('utf-8-sig'))
    before = physical(root)
    client.rpc('initialize', protocolVersion='2025-11-25')
    assert (len(data['queries']), len(data['absent'])) == counts
    misses = []
    for case in data['queries']:
        answer = ok(client, 'ask', query=case['query'])
        assert len(answer) <= 8000 and 'secret.gd' not in answer
        if not set(evidence(answer, data['files'])[:3]).intersection(case['accept']):
            misses.append((case['query'], answer))
    for query in data['absent']:
        answer = ok(client, 'ask', query=query)
        assert 'недостаточно данных' in answer and 'res://' not in answer, (query, answer)
    assert len(misses) <= allowed_misses, misses
    assert physical(root) == before
