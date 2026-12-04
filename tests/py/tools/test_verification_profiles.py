"""Profile scope must not silently turn strict acceptance into a smoke test."""

import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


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
        calls.append(('pytest', list(targets), list(extra)))
        return 'ok', 'tests fixture'

    monkeypatch.setattr(gate.selfcheck, 'check_module', module_check)
    monkeypatch.setattr(gate.selfcheck, 'check_unit', unit_check)
    monkeypatch.setattr(gate.selfcheck, 'check_corpus', corpus_check)
    monkeypatch.setattr(gate.run_tests, 'run_suite', suite)
    return gate, calls


@pytest.mark.parametrize('argv', [
    ['quick'], ['quick', '--test', 'tests/py/tools', '--phase', 'offline'],
    ['full', '--module', 'area.first'], ['release', '--test', 'tests/py/tools'],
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
                     ('corpus', 'area.first'), ('pytest', ['selected/test_case.py'], [])]
    assert [c['name'] for c in result['checks'][:4]] == ['layers', 'limits', 'contract', 'security']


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
    suites = [c for c in calls if c[0] == 'pytest']
    assert suites[0][1] == ['python/modules', 'tests/py']
    assert '--ignore=tests/py/live' in suites[0][2]
    assert suites[1][1] == ['tests/py/live']
    assert not any(c[0] == 'unit' for c in calls)  # Already included in the complete suite.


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
