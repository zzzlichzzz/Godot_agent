"""New A2 tests call canonical functions against the twice-observed native oracle."""
import hashlib
import json
import os
from contextlib import nullcontext

import pytest

from .observations import CORPUS, ROOT, TARGETS, cases, observe
from .action_path_capture import PATH_SUFFIXES, transport_action_metadata
from .refactor_path_capture import FILES as REFACTOR_FILES, transport_refactor_metadata
from .case_identity_capture import ALIASES, captured_case_identity, transport_case_metadata
from tests.py.mcp_release_revision import before_mcp_release
from tests.py.patch_diagnostic_revision import before_patch_diagnostics
from .mcp_diagnostic_revision import CASE as MCP_DIAGNOSTIC_CASE, transport_diagnostic
from .scene_plan_revision import CASE_IDS as SCENE_PLAN_CASES, transport_scene_plan
from tools.native_stage_revision import before_file_transfers


def pin(path):
    rel = path.relative_to(ROOT).as_posix()
    raw = before_file_transfers(rel, path.read_bytes())
    raw = before_mcp_release(rel, before_patch_diagnostics(rel, raw))
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
            'LF': raw.count(b'\n'), 'CRLF': raw.count(b'\r\n')}


@pytest.mark.parametrize('name', list(TARGETS))
def test_verbatim_reference(name):
    manifest = json.loads((CORPUS/'manifest.json').read_text('utf-8'))
    path = ROOT/(TARGETS[name].replace('.', '/')+'.py')
    assert path.is_file(), 'A2 canonical target genuinely absent before code'
    assert pin(path) == manifest['provenance']['sources'][name]


def test_native_corpus_integrity():
    manifest = json.loads((CORPUS/'manifest.json').read_text('utf-8'))
    assert manifest['module'] == 'assistant.judge'
    assert manifest['stage'] == 'A2/reference-read-prepare-only'
    assert manifest['public_judge_implemented'] is False
    assert manifest['case_count'] == 214
    assert manifest['oracle_runs'] == 2 and manifest['oracle_differences'] == 0
    assert manifest['case_ids'] == [case['id'] for case in cases()]
    assert len(set(manifest['case_ids'])) == 214
    assert pin(CORPUS/'catalog.json') == manifest['catalog']
    for ident, expected in manifest['observations'].items():
        path = CORPUS/'observations'/(ident+'.json')
        assert pin(path) == expected, ident
        envelope = json.loads(path.read_text('utf-8'))
        assert envelope['before'] == envelope['after'], ident


@pytest.mark.parametrize('case', cases(), ids=lambda value: value['id'])
def test_native_parity(case, tmp_path):
    expected = json.loads((CORPUS/'observations'/(case['id']+'.json')).read_text('utf-8'))
    # ADR-0155: the pinned fixture contains no C# sources. Both successful
    # previews must now carry the empty scan digest, or None for an opted-out scan.
    if case['id'] in (REFACTOR_FILES.keys() | ALIASES.keys()) and case['function'].startswith('prepare_'):
        digest = None if case['id'] == 'file_refactor-rename-no-references' else hashlib.sha256(b'').hexdigest()
        for field in ('prepared', 'again'):
            plan = expected['result'][field]
            assert 'csharp_sources' not in plan
            plan['csharp_sources'] = digest
    capture = captured_case_identity(case, tmp_path/'canonical') if case['id'] in ALIASES else nullcontext()
    with capture:
        actual = observe(case, tmp_path/'canonical')
    if case['id'] in PATH_SUFFIXES:
        native = actual
        actual = transport_action_metadata(case, native, source_separator=os.sep,
                                           target_separator='\\')
        assert transport_action_metadata(case, actual, source_separator='\\',
                                         target_separator=os.sep) == native
    elif case['id'] in REFACTOR_FILES:
        native = actual
        actual = transport_refactor_metadata(case, native, source_separator=os.sep,
                                             target_separator='\\')
        assert transport_refactor_metadata(case, actual, source_separator='\\',
                                           target_separator=os.sep) == native
    elif case['id'] in ALIASES:
        native = actual
        actual = transport_case_metadata(case, native, source_separator=os.sep, target_separator='\\')
        assert transport_case_metadata(case, actual, source_separator='\\', target_separator=os.sep) == native
    elif case['id'] in SCENE_PLAN_CASES:
        current = actual
        actual = transport_scene_plan(case, current, source='current', target='historical',
                                      current_separator=os.sep)
        assert transport_scene_plan(case, actual, source='historical', target='current',
                                    current_separator=os.sep) == current
    elif case['id'] == MCP_DIAGNOSTIC_CASE['id']:
        current = actual
        actual = transport_diagnostic(case, current, source='current', target='historical')
        assert transport_diagnostic(case, actual, source='historical', target='current') == current
    assert actual == expected
