"""Release-path replay reports passing cases and respects module selection."""
import json
from pathlib import Path

import pytest

from tools import addon_release_replay as release
from tools import corpus_replay, snapshot_diff


FOLDER = Path(__file__).resolve().parents[3] / 'fixtures/corpus/deployment/updates'


@pytest.mark.parametrize('failed_count', [0, 1, 3, 6])
def test_passed_counter_counts_matches_not_failures(monkeypatch, failed_count):
    manifest = json.loads((FOLDER / 'manifest.json').read_text(encoding='utf-8'))
    records = json.loads((FOLDER / 'paths.json').read_text(encoding='utf-8'))
    paths = records['accepted'] + records['rejected']
    assert manifest['cases'] == len(paths) == 6
    wrong = paths[:failed_count]
    original = release.relative
    observed = []

    def policy(path):
        observed.append(path)
        if path in wrong:
            if path in records['accepted']:
                raise ValueError('injected refusal of an accepted path')
            return path  # Inject unsafe acceptance, not a new expected result.
        return original(path)

    monkeypatch.setattr(release, 'relative', policy)
    assert release.replay(FOLDER) == (
        6, 6 - failed_count, ['release path: ' + path for path in wrong])
    assert observed == paths


@pytest.mark.parametrize('only', [None, {'updates'}, {'updates', 'api'}, {'api'}, {'unrelated'}])
def test_release_route_runs_only_when_selected(monkeypatch, only):
    calls = []

    def replay(folder):
        calls.append(folder)
        return 6, 6, []

    monkeypatch.setattr(release, 'replay', replay)

    @corpus_replay.corpus_routes(lambda expected, actual: None)
    def ordinary(*args, **kwargs):
        raise AssertionError('Release manifests must not use ordinary replay')

    selected = not only or 'updates' in only
    assert ordinary({}, FOLDER, only) == ((6, 6, []) if selected else (0, 0, []))
    assert calls == ([FOLDER] if selected else [])


@pytest.mark.parametrize('module,expected_code', [('deployment.updates', 0), ('engine_kb.class_api', 2)])
def test_other_module_cannot_succeed_on_release_cases_alone(monkeypatch, capsys, module, expected_code):
    monkeypatch.setattr(snapshot_diff, 'corpora', lambda: [FOLDER])
    monkeypatch.setattr(snapshot_diff, 'module_tools',
                        lambda name: {'updates'} if name == 'deployment.updates' else {'api'})
    assert snapshot_diff.main(['snapshot_diff.py', module, '--json']) == expected_code
    lines = capsys.readouterr().out.splitlines()
    verdict = json.loads(lines[-1])
    if module == 'deployment.updates':
        assert verdict['status'] == 'ok'
        assert json.loads(lines[-2]) == [{'corpus': 'fixtures/corpus/deployment/updates',
                                         'cases': 6, 'passed': 6, 'failures': []}]
    else:
        assert verdict['status'] == 'not_implemented'
        assert len(lines) == 1
