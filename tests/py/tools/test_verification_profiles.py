"""Profile scope must not silently turn strict acceptance into a smoke test."""

import importlib.util
import io
import json
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
PATCH_TEST = ('tests/py/tools/test_verification_profiles.py::'
              'test_quick_only_runs_selected_owners_and_regressions')


def load_gate():
    spec = importlib.util.spec_from_file_location('verification_gate', ROOT / 'tools/verify.py')
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


@pytest.fixture
def prepared(monkeypatch):
    gate = load_gate()
    calls = []
    monkeypatch.setattr(gate, 'source_identity', lambda: {'commit': 'same', 'source_sha256': 'same'})
    monkeypatch.setattr(gate, 'patch_behavior_identity', lambda *_: 'behavior')
    monkeypatch.setattr(gate, 'native_binary_identity', lambda: 'same-binary')
    monkeypatch.setattr(gate, 'live_environment', lambda: ('ok', 'native fixture'))
    monkeypatch.setattr(gate.selfcheck, 'run_check', lambda *a: ('ok', 'static fixture'))
    modules = [SimpleNamespace(spec=SimpleNamespace(id=name)) for name in ('area.first', 'area.second')]
    monkeypatch.setattr(gate.selfcheck, '_catalogue', lambda: (modules, []))

    def module_check(name, *_):
        calls.append(('module', name))
        return 'ok', name

    def unit_check(name, *_):
        calls.append(('unit', name))
        return 'ok', name

    def corpus_check(name):
        calls.append(('corpus', name))
        return 'ok', name

    def suite(targets, extra=(), **kwargs):
        calls.append(('pytest', list(targets), list(extra), kwargs.get('timeout')))
        return 'ok', 'tests fixture'

    monkeypatch.setattr(gate.selfcheck, 'check_module', module_check)
    monkeypatch.setattr(gate.selfcheck, 'check_unit', unit_check)
    monkeypatch.setattr(gate.selfcheck, 'check_corpus', corpus_check)
    monkeypatch.setattr(gate.run_tests, 'run_suite', suite)
    return gate, calls


def patch_evidence(gate, environment):
    names = ['area.first:module', 'area.first:unit', 'area.first:corpus', 'selected-tests']
    return {
        'profile': 'patch', 'status': 'ok', 'patch_complete': True,
        'platform': gate.sys.platform,
        'source': {'commit': 'previous-commit', 'source_sha256': 'same'},
        'patch_behavior_sha256': 'behavior',
        'selection': {'modules': ['area.first'], 'tests': [PATCH_TEST], 'artifacts': []},
        'environment': environment, 'native_server_sha256': 'same-binary',
        'checks': [{'name': name, 'status': 'ok', 'detail': 'passed before'} for name in names],
    }


@pytest.mark.parametrize('argv', [
    ['quick'], ['quick', '--test', 'tests/py/tools', '--phase', 'offline'],
    ['patch'], ['patch', '--module', 'area.first'],
    ['patch', '--test', 'tests/py/tools'],
    ['patch', '--module', '../outside', '--test', 'tests/py/tools'],
    ['patch', '--module', 'area.first', '--test', '../outside.py'],
    ['patch', '--module', 'area.first', '--test', 'missing/test.py'],
    ['quick', '--test', PATCH_TEST, '--artifact', 'linux'],
    ['full', '--module', 'area.first'], ['full', '--artifact', 'linux'],
    ['release', '--test', 'tests/py/tools'],
])
def test_partial_or_unspecified_acceptance_is_rejected(argv):
    gate = load_gate()
    with pytest.raises(ValueError):
        gate.validate(gate.parser().parse_args(argv))


def test_quick_only_runs_selected_owners_and_regressions(prepared, monkeypatch):
    gate, calls = prepared
    monkeypatch.setattr(gate.selfcheck, '_catalogue', lambda: pytest.fail('whole-project discovery'))
    result = gate.execute_profile(gate.parser().parse_args([
        'quick', '--module', 'area.first', '--test', 'selected/test_case.py']))
    assert result['status'] == 'ok' and not result['native_complete']
    assert calls == [('module', 'area.first'), ('unit', 'area.first'),
                     ('corpus', 'area.first'), ('pytest', ['selected/test_case.py'], [], 900)]
    assert [c['name'] for c in result['checks'][:4]] == ['layers', 'limits', 'contract', 'security']


def test_patch_runs_only_selected_owners_and_regressions(prepared):
    gate, calls = prepared
    result = gate.execute_profile(gate.parser().parse_args([
        'patch', '--module', 'area.first', '--test', PATCH_TEST]))
    assert result['status'] == 'ok' and result['patch_complete']
    assert not result['native_complete']
    assert result['selection'] == {
        'modules': ['area.first'], 'tests': [PATCH_TEST], 'artifacts': []}
    assert calls == [
        ('module', 'area.first'), ('unit', 'area.first'), ('corpus', 'area.first'),
        ('pytest', [PATCH_TEST], gate.platform_exclusions(gate.sys.platform),
         gate.PATCH_SUITE_TIMEOUT),
    ]


def test_patch_selection_records_affected_platform_artifacts(prepared):
    gate, _ = prepared
    report = gate.execute_profile(gate.parser().parse_args([
        'patch', '--module', 'area.first', '--test', PATCH_TEST,
        '--artifact', 'windows', '--artifact', 'linux']))
    assert report['selection']['artifacts'] == ['linux', 'windows']


@pytest.mark.parametrize('status', ['fail', 'needs_live', 'not_implemented'])
def test_patch_does_not_accept_failed_or_skipped_selected_tests(prepared, monkeypatch, status):
    gate, _ = prepared
    monkeypatch.setattr(gate.run_tests, 'run_suite', lambda *a, **kw: (status, 'blocked'))
    report = gate.execute_profile(gate.parser().parse_args([
        'patch', '--module', 'area.first', '--test', PATCH_TEST]))
    assert report['status'] == 'fail' and not report['patch_complete']


def test_patch_reuses_matching_prior_checks_but_reruns_static_guards(prepared, monkeypatch, tmp_path):
    gate, calls = prepared
    environment = {'python': '3.11', 'platform': gate.sys.platform, 'os': 'fixture', 'tools': {}}
    monkeypatch.setattr(gate, 'environment_identity', lambda: environment)
    payload = patch_evidence(gate, environment)
    payload['source']['source_sha256'] = 'different-because-prose-or-workflow-changed'
    evidence = tmp_path / 'prior-patch.json'
    evidence.write_text(json.dumps(payload), encoding='utf-8')

    report = gate.execute_profile(gate.parser().parse_args([
        'patch', '--module', 'area.first', '--test', PATCH_TEST,
        '--reuse-report', str(evidence)]))

    assert report['status'] == 'ok' and report['patch_complete']
    assert report['source']['commit'] == 'same'
    assert report['reused']['source_commit'] == 'previous-commit'
    assert report['reused']['checks'] == [
        'area.first:module', 'area.first:unit', 'area.first:corpus', 'selected-tests']
    assert calls == []
    assert all(item['status'] == 'ok' for item in report['checks'])


@pytest.mark.parametrize('malformed', [None, {'source': None}, {'checks': 'not-a-list'}])
def test_patch_reuse_rejects_malformed_evidence(prepared, monkeypatch, tmp_path, malformed):
    gate, _ = prepared
    environment = {'python': '3.11', 'platform': gate.sys.platform, 'os': 'fixture', 'tools': {}}
    monkeypatch.setattr(gate, 'environment_identity', lambda: environment)
    payload = patch_evidence(gate, environment) if malformed is not None else None
    if malformed is not None:
        payload.update(malformed)
    evidence = tmp_path / 'malformed-patch.json'
    evidence.write_text(json.dumps(payload), encoding='utf-8')

    with pytest.raises(ValueError, match='reuse report'):
        gate.execute_profile(gate.parser().parse_args([
            'patch', '--module', 'area.first', '--test', PATCH_TEST,
            '--reuse-report', str(evidence)]))


def test_patch_requires_a_packaged_server_fingerprint(prepared, monkeypatch):
    gate, _ = prepared
    monkeypatch.setattr(gate, 'native_binary_identity', lambda: None)
    with pytest.raises(ValueError, match='GODOT_AGENT_TEST_SERVER_EXE'):
        gate.execute_profile(gate.parser().parse_args([
            'patch', '--module', 'area.first', '--test', PATCH_TEST]))


def test_patch_behavior_identity_ignores_prose_but_hashes_code_and_tests(tmp_path, monkeypatch):
    import hashlib
    import subprocess

    gate = load_gate()
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    for relative, content in {
        'tools/verify.py': 'print("before")\n',
        'tools/README.md': 'prose before\n',
        'docs/release.md': 'prose before\n',
        'tests/py/test_gate.py': 'assert True\n',
        'tests/py/final_t1/test_final_package_docs.py': 'def test_docs(): pass\n',
        'fixtures/case.md': 'fixture before\n',
        'fixtures/case.bin': 'fixture bytes before',
        'fixtures/unclassified.asset': 'unknown fixture bytes before',
        'tests/py/testdata/input.html': '<p>test fixture before</p>\n',
        'python/modules/assistant/write/prompt.md': 'system input before\n',
        'plugin.gd': 'extends EditorPlugin\n',
        'plugin.gd.uid': 'uid://before\n',
        'python/dist/godot_agent_server.exe': 'candidate before',
        '.github/workflows/verification.yml': 'name: before\n',
    }.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    subprocess.run(['git', 'add', '.'], cwd=tmp_path, check=True)
    monkeypatch.setattr(gate, 'ROOT', tmp_path)

    before = gate.patch_behavior_identity()
    (tmp_path / 'tools/README.md').write_text('prose after\n', encoding='utf-8')
    assert gate.patch_behavior_identity() == before
    (tmp_path / 'docs/release.md').write_text('prose after\n', encoding='utf-8')
    assert gate.patch_behavior_identity() == before
    docs_test = 'tests/py/final_t1/test_final_package_docs.py'
    docs_before = gate.patch_behavior_identity([docs_test])
    assert docs_before != before
    (tmp_path / 'docs/release.md').write_text('changed docs input\n', encoding='utf-8')
    assert gate.patch_behavior_identity([docs_test]) != docs_before
    (tmp_path / 'python/dist/godot_agent_server.exe').write_text('candidate after', encoding='utf-8')
    assert gate.patch_behavior_identity() == before
    (tmp_path / 'fixtures/case.md').write_text('fixture after\n', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / 'fixtures/case.md').write_text('fixture before\n', encoding='utf-8')
    (tmp_path / 'fixtures/case.bin').write_text('fixture bytes after', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / 'fixtures/case.bin').write_text('fixture bytes before', encoding='utf-8')
    (tmp_path / 'fixtures/unclassified.asset').write_text('unknown fixture bytes after', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / 'fixtures/unclassified.asset').write_text('unknown fixture bytes before', encoding='utf-8')
    (tmp_path / 'tests/py/testdata/input.html').write_text('<p>test fixture after</p>\n', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / 'tests/py/testdata/input.html').write_text('<p>test fixture before</p>\n', encoding='utf-8')
    (tmp_path / 'python/modules/assistant/write/prompt.md').write_text('system input after\n', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / 'python/modules/assistant/write/prompt.md').write_text('system input before\n', encoding='utf-8')
    (tmp_path / 'plugin.gd.uid').write_text('uid://after\n', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / 'plugin.gd.uid').write_text('uid://before\n', encoding='utf-8')
    (tmp_path / '.github/workflows/verification.yml').write_text('name: after\n', encoding='utf-8')
    assert gate.patch_behavior_identity() != before
    (tmp_path / '.github/workflows/verification.yml').write_text('name: before\n', encoding='utf-8')
    (tmp_path / 'tools/verify.py').write_text('print("after")\n', encoding='utf-8')
    assert gate.patch_behavior_identity() != before


def test_patch_behavior_identity_includes_git_inexpressible_fixtures(tmp_path, monkeypatch):
    import hashlib
    import subprocess

    gate = load_gate()
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / 'tools').mkdir()
    (tmp_path / 'tools/verify.py').write_text('pass\n', encoding='utf-8')
    subprocess.run(['git', 'add', '.'], cwd=tmp_path, check=True)
    monkeypatch.setattr(gate, 'ROOT', tmp_path)
    fixture_state = b'captured fixture A'
    monkeypatch.setattr(
        gate, 'fixture_fingerprint', lambda _root: hashlib.sha256(fixture_state).digest())

    first = gate.patch_behavior_identity()
    fixture_state = b'captured fixture B'
    assert gate.patch_behavior_identity() != first


def test_environment_identity_binds_python_runtime_and_behavior_env(tmp_path, monkeypatch):
    gate = load_gate()
    executable = tmp_path / 'python.exe'
    executable.write_bytes(b'python-a')
    monkeypatch.setattr(gate.sys, 'executable', str(executable))
    monkeypatch.setattr(gate.importlib.metadata, 'distributions', lambda: [
        SimpleNamespace(metadata={'Name': 'pytest'}, version='9.1')])
    monkeypatch.setenv('GODOT_AGENT_PATCH_TEST_FLAG', 'first')
    first = gate.environment_identity()
    monkeypatch.setenv('GODOT_AGENT_PATCH_TEST_FLAG', 'second')
    assert gate.environment_identity() != first
    monkeypatch.setenv('GODOT_AGENT_PATCH_TEST_FLAG', 'first')
    monkeypatch.setenv('DISPLAY', ':99')
    display = gate.environment_identity()
    monkeypatch.setenv('DISPLAY', ':123')
    assert gate.environment_identity() == display
    monkeypatch.delenv('DISPLAY')
    assert gate.environment_identity() != display
    executable.write_bytes(b'python-b')
    assert gate.environment_identity() != first


@pytest.mark.parametrize('mismatch', ['behavior', 'selection', 'artifacts', 'environment', 'binary', 'result'])
def test_patch_reuse_rejects_stale_or_incomplete_evidence(prepared, monkeypatch, tmp_path, mismatch):
    gate, _ = prepared
    environment = {'python': '3.11', 'platform': gate.sys.platform, 'os': 'fixture', 'tools': {}}
    monkeypatch.setattr(gate, 'environment_identity', lambda: environment)
    payload = patch_evidence(gate, environment)
    if mismatch == 'behavior':
        payload['patch_behavior_sha256'] = 'different'
    elif mismatch == 'selection':
        payload['selection']['tests'] = ['tests/py/tools']
    elif mismatch == 'artifacts':
        payload['selection']['artifacts'] = ['windows']
    elif mismatch == 'environment':
        payload['environment'] = dict(environment, python='other')
    elif mismatch == 'binary':
        payload['native_server_sha256'] = 'different-binary'
    else:
        payload['status'] = 'fail'
        payload['patch_complete'] = False
    evidence = tmp_path / 'stale-patch.json'
    evidence.write_text(json.dumps(payload), encoding='utf-8')

    with pytest.raises(ValueError, match='reuse report'):
        gate.execute_profile(gate.parser().parse_args([
            'patch', '--module', 'area.first', '--test', PATCH_TEST,
            '--reuse-report', str(evidence)]))


def test_json_progress_survives_windows_legacy_stdout(prepared, monkeypatch):
    gate, _ = prepared
    monkeypatch.setattr(gate.selfcheck, 'run_check', lambda *a: ('ok', 'проверка 日本語'))
    raw = io.BytesIO()
    output = io.TextIOWrapper(raw, encoding='cp1252')
    monkeypatch.setattr(gate.sys, 'stdout', output)
    result = gate.execute_profile(gate.parser().parse_args(['quick', '--test', 'fixture']))
    output.flush()
    records = [json.loads(line) for line in raw.getvalue().decode('cp1252').splitlines()]
    assert result['status'] == 'ok' and records[0]['detail'] == 'проверка 日本語'
    output.detach()


@pytest.mark.parametrize('profile', ['full', 'release'])
def test_strict_profiles_cover_every_owner_and_both_test_phases(prepared, profile):
    gate, calls = prepared
    result = gate.execute_profile(gate.parser().parse_args([profile]))
    assert result['status'] == 'ok' and result['native_complete']
    for name in ('area.first', 'area.second'):
        assert ('module', name) in calls and ('corpus', name) in calls
    suites = sorted(c for c in calls if c[0] == 'pytest')
    native = list(gate.platform_exclusions(gate.sys.platform))
    assert suites == [
        ('pytest', ['python/modules', 'tests/py'], ['--ignore=tests/py/live', *native], 4500),
        ('pytest', ['tests/py/live'], native, 4500),
    ]
    assert not any(c[0] == 'unit' for c in calls)  # Already included in the complete suite.


@pytest.mark.parametrize('profile', ['full', 'release'])
def test_strict_suites_overlap_with_independent_seventy_five_minute_budgets(prepared, monkeypatch, profile):
    gate, calls = prepared
    together = Barrier(2, timeout=5)

    def suite(targets, *, timeout, **kwargs):
        assert ('corpus', 'area.second') in calls
        assert timeout == gate.STRICT_SUITE_TIMEOUT == 4500
        assert kwargs.get('isolated_profile', False) is (targets != [gate.LIVE])
        together.wait()  # Neither complete suite can wait for the other to finish.
        return 'ok', targets[0]

    monkeypatch.setattr(gate.run_tests, 'run_suite', suite)
    result = gate.execute_profile(gate.parser().parse_args([profile]))
    assert result['native_complete'], result['checks'][-3:]
    assert sorted((c['name'], c['detail']) for c in result['checks'] if c['name'].startswith('all-')) == [
        ('all-native-live-tests', 'tests/py/live'), ('all-offline-tests', 'python/modules')]


@pytest.mark.parametrize('bad', ['all-offline-tests', 'all-native-live-tests'])
@pytest.mark.parametrize('failure', ['needs_live', 'exception'])
def test_one_incomplete_suite_blocks_and_preserves_the_other_verdict(prepared, monkeypatch, bad, failure):
    gate, _ = prepared

    def suite(targets, **kwargs):
        if (targets == [gate.LIVE]) == (bad == 'all-native-live-tests'):
            if failure == 'exception':
                raise OSError('interrupted')
            return failure, 'skipped'
        return 'ok', 'complete'

    monkeypatch.setattr(gate.run_tests, 'run_suite', suite)
    result = gate.execute_profile(gate.parser().parse_args(['release']))
    assert result['status'] == 'fail' and not result['native_complete']
    expected = {'all-offline-tests': 'ok', 'all-native-live-tests': 'ok'}
    expected[bad] = 'fail' if failure == 'exception' else failure
    assert {c['name']: c['status'] for c in result['checks'] if c['name'].startswith('all-')} == expected


def test_missing_live_prerequisite_still_reports_offline_result(prepared, monkeypatch):
    gate, calls = prepared
    monkeypatch.setattr(gate, 'live_environment', lambda: ('needs_live', 'missing browser'))
    result = gate.execute_profile(gate.parser().parse_args(['full']))
    assert result['status'] == 'fail' and not result['native_complete']
    assert [c[1] for c in calls if c[0] == 'pytest'] == [['python/modules', 'tests/py']]
    assert ('all-offline-tests', 'ok') in [(c['name'], c['status']) for c in result['checks']]


def test_offline_phase_is_never_complete_acceptance(prepared):
    gate, calls = prepared
    report = gate.execute_profile(gate.parser().parse_args(['full', '--phase', 'offline']))
    assert report['status'] == 'ok' and not report['native_complete']
    assert not any(c[0] == 'pytest' and c[1] == ['tests/py/live'] for c in calls)


def test_plans_are_visible_but_are_not_counted_as_passing_module_checks(prepared):
    from python.runtime.module_plans import PLANNED_MODULES
    gate, calls = prepared
    report = gate.execute_profile(gate.parser().parse_args(['full', '--phase', 'offline']))
    discovery = next(check for check in report['checks'] if check['name'] == 'discovery')
    assert discovery['status'] == 'ok'
    assert '2 implemented module manifests' in discovery['detail']
    assert '13 explicitly planned scaffolds' in discovery['detail']
    assert all(name in discovery['detail'] for name in PLANNED_MODULES)
    for kind in ('module', 'corpus'):
        assert [call[1] for call in calls if call[0] == kind] == ['area.first', 'area.second']


@pytest.mark.parametrize('status', ['fail', 'needs_live', 'not_implemented'])
def test_any_incomplete_check_blocks_strict_result(prepared, monkeypatch, status):
    gate, _ = prepared
    monkeypatch.setattr(gate.run_tests, 'run_suite', lambda *a, **kw: (status, 'blocked'))
    result = gate.execute_profile(gate.parser().parse_args(['full']))
    assert result['status'] == 'fail' and not result['native_complete']


@pytest.mark.parametrize('identity', ['source_identity', 'native_binary_identity'])
def test_changing_sources_or_binary_invalidates_result(prepared, monkeypatch, identity):
    gate, _ = prepared
    values = iter(['before', 'after'])
    monkeypatch.setattr(gate, identity, lambda: next(values))
    report = gate.execute_profile(gate.parser().parse_args(['full']))
    assert report['status'] == 'fail' and not report['native_complete']


def test_missing_native_environment_does_not_run_live_tests(prepared, monkeypatch):
    gate, calls = prepared
    monkeypatch.setattr(gate, 'live_environment', lambda: ('needs_live', 'missing native tool'))
    report = gate.execute_profile(gate.parser().parse_args(['release', '--phase', 'live']))
    assert report['status'] == 'fail' and not calls


def test_missing_env_vars_are_not_treated_as_files(monkeypatch):
    gate = load_gate()
    for key in ('GODOT_AGENT_GODOT_BIN', 'GODOT_AGENT_TEST_SERVER_EXE',
                'GODOT_AGENT_CHROME_PATH', 'GODOT_AGENT_CHROMEDRIVER_PATH'):
        monkeypatch.delenv(key, raising=False)
    assert gate.live_environment()[0] == 'needs_live'


def test_platform_exceptions_are_narrow_and_complementary():
    gate = load_gate()
    windows = gate.platform_exclusions('win32')
    linux = gate.platform_exclusions('linux')
    assert all('--ignore=' + p in windows for p in gate.LINUX_FILES)
    assert all('--deselect=' + case in windows for case in gate.LINUX_CASES)
    assert all(case not in ' '.join(windows) for case in gate.WINDOWS_CASES)
    assert all('--deselect=' + case in linux for case in gate.WINDOWS_CASES)
    assert not any('--ignore=' + p in linux for p in gate.LINUX_FILES)
    with pytest.raises(ValueError):
        gate.platform_exclusions('darwin')


def test_push_folded_quick_is_one_shell_command():
    import shlex
    workflow = (ROOT / '.github/workflows/verification.yml').read_text('utf-8')
    quick = workflow.split('  full-linux:', 1)[0]
    body = quick.split('        run: >-\n', 1)[1]
    lines = [line for line in body.splitlines() if line.strip()]
    assert lines and all(line.startswith('          ') and not line.startswith('           ')
                         for line in lines), 'More-indented YAML keeps newlines inside the shell command'
    args = shlex.split(' '.join(line[10:] for line in lines))
    assert args[:4] == ['python', '-B', 'tools/verify.py', 'quick']
    assert len(args) > 4 and len(args[4:]) % 2 == 0
    assert all(args[index] == '--test' for index in range(4, len(args), 2))


def test_real_windows_sharing_capture_remains_mandatory_on_windows():
    gate = load_gate()
    node = ('tests/py/engine_cache/test_history_reference.py::'
            'test_history_corpus[history-023-busy-real-Windows-file]')
    assert node in gate.WINDOWS_CASES
    assert '--deselect=' + node in gate.platform_exclusions('linux')
    assert not any(node in option for option in gate.platform_exclusions('win32'))
    portable = 'tests/py/engine_cache/test_history_reference.py::test_save_with_real_open_reader'
    for platform in ('win32', 'linux'):
        assert not any('test_history_reference.py' in option and '--ignore=' in option
                       for option in gate.platform_exclusions(platform))
        assert '--deselect=' + portable not in gate.platform_exclusions(platform)


def test_windows_driver_latency_cases_do_not_hide_portable_cache_tests():
    gate = load_gate()
    for mode in ('True', 'False'):
        node = ('tests/py/live/test_browser_startup_latency.py::'
                'test_owned_browser_start_and_first_navigation[' + mode + ']')
        assert node in gate.WINDOWS_CASES
        assert '--deselect=' + node in gate.platform_exclusions('linux')
        assert not any(node in flag for flag in gate.platform_exclusions('win32'))
    for platform in ('linux', 'win32'):
        assert not any('test_windows_cached_driver.py' in flag for flag in gate.platform_exclusions(platform))


def test_packaged_server_launch_is_windows_only_without_skipping_linux_binding_case():
    gate = load_gate()
    launch = ('tests/py/live/test_server_launch_responsiveness.py::'
              'test_server_autostart_keeps_editor_responsive')
    linux_binding = ('tests/py/panel_tf/test_exe_bootstrap.py::'
                     'test_linux_panel_server_launch_can_bind_its_parent_editor')
    assert launch in gate.WINDOWS_CASES
    assert '--deselect=' + launch in gate.platform_exclusions('linux')
    assert not any(launch in flag for flag in gate.platform_exclusions('win32'))
    assert linux_binding in gate.LINUX_CASES
    assert '--deselect=' + linux_binding in gate.platform_exclusions('win32')
    assert not any(linux_binding in flag for flag in gate.platform_exclusions('linux'))


def test_failed_discovery_blocks_even_when_loaded_modules_pass(prepared, monkeypatch):
    gate, _ = prepared
    monkeypatch.setattr(gate.selfcheck, '_catalogue', lambda: ([], [{'module': 'broken'}]))
    report = gate.execute_profile(gate.parser().parse_args(['full', '--phase', 'offline']))
    assert report['status'] == 'fail'


def test_workflow_routes_do_not_build_linux_on_ordinary_push():
    text = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    linux = (ROOT / '.github/workflows/linux-server.yml').read_text(encoding='utf-8')
    assert '  push:' not in linux
    assert '  workflow_call:' in linux and '  workflow_dispatch:' in linux
    assert "if: github.event_name == 'push'" in text
    assert text.count("if: github.event_name != 'push'") == 2
    assert 'needs: [full-linux, full-windows]' in text
    assert 'contents: read' in text and 'contents: write' not in text
    assert 'tools/verify.py' in text and 'tools/verify.py' in linux
    assert 'check_native_junit.py dock' in linux and 'check_native_junit.py archive' in linux
    assert 'mint_browser_packages.sh' in linux


def test_patch_workflows_allow_prior_platform_evidence_reuse():
    windows = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    linux = (ROOT / '.github/workflows/linux-server.yml').read_text(encoding='utf-8')
    for workflow, artifact, report in (
        (windows, 'windows-verification-evidence', 'windows-verification.json'),
        (linux, 'linux-verification-evidence', 'linux-verification.json'),
    ):
        assert 'reuse_run_id:' in workflow
        assert 'actions: read' in workflow
        assert 'actions/download-artifact@v4.3.0' in workflow
        assert 'name: ' + artifact in workflow
        assert 'run-id: ${{ inputs.reuse_run_id }}' in workflow
        assert 'github-token: ${{ github.token }}' in workflow
        assert report in workflow
        assert '--reuse-report' in workflow
    assert "if: env.VERIFY_PROFILE == 'patch' && env.REUSE_RUN_ID != ''" in windows
    assert "if: env.VERIFY_PROFILE == 'patch' && env.REUSE_RUN_ID != ''" in linux
    assert "xvfb-run -a python - <<'PY'" in linux


def test_patch_workflows_build_only_declared_artifacts_before_reuse():
    windows = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    linux = (ROOT / '.github/workflows/linux-server.yml').read_text(encoding='utf-8')
    assert 'options: [none, windows, linux, both]' in windows
    for workflow in (windows, linux):
        assert "env.PATCH_ARTIFACTS == 'both'" in workflow
        assert 'env.REUSE_RUN_ID == ' in workflow
    assert 'python tools/build_http_exe.py --candidate --work "$env:RUNNER_TEMP/candidate"' in windows
    assert 'python tools/build_http_exe.py --work "$RUNNER_TEMP/candidate" --candidate' in linux
    candidate_upload = windows.split('name: windows-server-candidate', 1)[0].rsplit('      - uses: actions/upload-artifact@v7.0.2', 1)[1]
    assert 'if: always()' not in candidate_upload
    assert "Verify the committed Windows release binary" in windows
    assert 'Verify and archive the committed Linux release binary' in linux
    assert "if: env.VERIFY_PROFILE == 'full' || env.VERIFY_PROFILE == 'release' || (env.VERIFY_PROFILE == 'patch' && (env.PATCH_ARTIFACTS == 'linux' || env.PATCH_ARTIFACTS == 'both'))" in linux
    verification = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    assert 'Require both selected native verification jobs' in verification


def test_patch_dispatch_uses_the_cross_platform_verification_workflow():
    linux = (ROOT / '.github/workflows/linux-server.yml').read_text(encoding='utf-8')
    standalone = linux.split('  workflow_call:', 1)[0]
    reusable = linux.split('  workflow_call:', 1)[1]
    assert 'options: [full, release]' in standalone
    assert 'options: [patch, full, release]' not in standalone
    assert 'profile:' in reusable and 'type: string' in reusable
    verification = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    assert 'options: [patch, full, release]' in verification
    assert 'with:\n      profile: ${{ inputs.profile || \'full\' }}' in verification
    assert 'needs: [full-linux, full-windows]' in verification
    assert "return os.environ.get(name, '').split()" in linux
    assert "$env:PATCH_TESTS -split '\\s+'" in verification


def test_workflow_job_names_identify_the_selected_patch_gate():
    text = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    assert "name: Linux ${{ inputs.profile || 'full' }} verification" in text
    assert "name: Windows ${{ inputs.profile || 'full' }} verification" in text
    assert "inputs.profile == 'patch' && 'Patch verification'" in text


def test_push_covers_development_and_frozen_release_lines():
    text = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    push = text.split('  push:\n', 1)[1].split('  pull_request:\n', 1)[0]
    branches = next(line.split(':', 1)[1] for line in push.splitlines()
                    if line.strip().startswith('branches:'))
    patterns = {part.strip().strip("'\"")
                for part in branches.strip().strip('[]').split(',')}
    assert patterns == {'development', 'release/**'}


@pytest.mark.parametrize('removed', ['development', 'release/**'])
def test_push_rejects_missing_working_line(tmp_path, monkeypatch, removed):
    source = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    line = "    branches: [development, 'release/**']\n"
    assert source.count(line) == 1
    remaining = 'release/**' if removed == 'development' else 'development'
    workflow = tmp_path / '.github/workflows/verification.yml'
    workflow.parent.mkdir(parents=True)
    workflow.write_text(source.replace(line, f"    branches: ['{remaining}']\n", 1),
                        encoding='utf-8')
    monkeypatch.setitem(globals(), 'ROOT', tmp_path)
    with pytest.raises(AssertionError):
        test_push_covers_development_and_frozen_release_lines()


def test_push_quick_cannot_cancel_dispatched_native_acceptance():
    text = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    group = next(line.strip() for line in text.splitlines() if line.startswith('  group:'))
    assert '${{ github.event_name }}' in group
    assert '${{ github.ref }}' in group
    assert '  cancel-in-progress: true' in text
    assert '--test tests/py/integration/test_file_refactor.py' in text


def test_push_runs_real_portable_public_ask_log_and_link_probes():
    text = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    quick = text.split('  full-linux:', 1)[0]
    for name in ('test_native_append_is_profile_local_crlf_and_payload_idempotent',
                 'test_native_strict_rotation_is_exercised_through_public_ask',
                 'test_legacy_history_junction_outside_profile_is_denied',
                 'test_physical_junction_outside_project_is_denied_through_public_ask'):
        assert '--test python/modules/context/ask/tests/test_public.py::' + name in quick
    default = ('python/modules/context/ask/tests/test_public.py::'
               'test_real_default_composition_registers_ask_and_returns_map_fragments')
    diagnostic = 'tests/py/context/test_default_ask_diagnostics.py'
    aliases = ('tests/py/context/test_default_ask_root_alias.py',
               'tests/py/security/test_scan_root_aliases.py',
               'tests/py/security/test_scan_root_alias_isolation.py')
    for target in (default, diagnostic, *aliases):
        assert '--test ' + target in quick, target


@pytest.mark.parametrize('target', [
    'python/modules/context/ask/tests/test_public.py::'
    'test_real_default_composition_registers_ask_and_returns_map_fragments',
    'tests/py/context/test_default_ask_diagnostics.py',
    'tests/py/context/test_default_ask_root_alias.py',
    'tests/py/security/test_scan_root_aliases.py',
    'tests/py/security/test_scan_root_alias_isolation.py',
])
def test_push_rejects_missing_default_ask_diagnostic_target(tmp_path, monkeypatch, target):
    source = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    line = '          --test ' + target + '\n'
    assert source.count(line) == 1
    workflow = tmp_path / '.github/workflows/verification.yml'
    workflow.parent.mkdir(parents=True)
    workflow.write_text(source.replace(line, '', 1), encoding='utf-8')
    monkeypatch.setitem(globals(), 'ROOT', tmp_path)
    with pytest.raises(AssertionError) as failure:
        test_push_runs_real_portable_public_ask_log_and_link_probes()
    assert target in str(failure.value)


def test_push_prepares_pinned_godot_before_default_ask():
    text = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    quick = text.split('  full-linux:', 1)[0]
    name = '      - name: Install pinned Godot for genuine default composition\n'
    assert name in quick, 'missing pinned Godot setup'
    assert quick.index(name) < quick.index('          python -B tools/verify.py quick')
    setup = quick.split(name, 1)[1].split('      - ', 1)[0]
    for required in (
        'working-directory: ${{ runner.temp }}',
        'editor=Godot_v4.6.3-stable_linux.x86_64',
        'curl -fsSL --retry 3 -o godot.zip "https://github.com/godotengine/'
        'godot-builds/releases/download/4.6.3-stable/$editor.zip"',
        "echo 'd0bc2113065e481c9c2c2b2c37daa4e8be3fe9e27f0ab9ab0b6096e9a37907f3  godot.zip' | sha256sum -c",
        'unzip -q godot.zip',
        'test -x "$editor"',
        '"$PWD/$editor" --headless --version',
        'echo "GODOT_AGENT_GODOT_BIN=$PWD/$editor" >> "$GITHUB_ENV"',
        'echo "GODOT_BIN=$PWD/$editor" >> "$GITHUB_ENV"',
    ):
        assert required in setup, required
    assert setup.index('sha256sum -c') < setup.index('unzip -q')
    assert setup.index('test -x') < setup.index('--headless --version')
    assert setup.index('--headless --version') < setup.index('GODOT_AGENT_GODOT_BIN=')


@pytest.mark.parametrize('fault', [
    'missing', 'late', 'checksum', 'unchecked_archive', 'not_executable',
    'no_probe', 'agent_environment', 'generic_environment', 'source_directory',
])
def test_push_rejects_broken_godot_preparation(tmp_path, monkeypatch, fault):
    source = (ROOT / '.github/workflows/verification.yml').read_text(encoding='utf-8')
    start = source.index('      - name: Install pinned Godot for genuine default composition\n')
    end = source.index('      - name: Static guards, tooling, transfers and native public ask IO\n', start)
    setup = source[start:end]
    if fault == 'missing':
        broken = source[:start] + source[end:]
    elif fault == 'late':
        broken = (source[:start] + source[end:]).replace('\n  full-linux:', '\n' + setup + '\n  full-linux:', 1)
    else:
        replacements = {
            'checksum': ('d0bc2113065e481c9c2c2b2c37daa4e8be3fe9e27f0ab9ab0b6096e9a37907f3', '0' * 64),
            'unchecked_archive': ('          unzip -q godot.zip\n', ''),
            'not_executable': ('          test -x "$editor"\n', ''),
            'no_probe': ('          "$PWD/$editor" --headless --version\n', ''),
            'agent_environment': ('          echo "GODOT_AGENT_GODOT_BIN=$PWD/$editor" >> "$GITHUB_ENV"\n', ''),
            'generic_environment': ('          echo "GODOT_BIN=$PWD/$editor" >> "$GITHUB_ENV"\n', ''),
            'source_directory': ('working-directory: ${{ runner.temp }}', 'working-directory: ${{ github.workspace }}'),
        }
        old, new = replacements[fault]
        assert setup.count(old) == 1
        changed = setup.replace(old, new, 1)
        if fault == 'unchecked_archive':
            changed = changed.replace('          editor=', '          unzip -q godot.zip\n          editor=', 1)
        broken = source[:start] + changed + source[end:]
    workflow = tmp_path / '.github/workflows/verification.yml'
    workflow.parent.mkdir(parents=True)
    workflow.write_text(broken, encoding='utf-8')
    monkeypatch.setitem(globals(), 'ROOT', tmp_path)
    with pytest.raises(AssertionError):
        test_push_prepares_pinned_godot_before_default_ask()
