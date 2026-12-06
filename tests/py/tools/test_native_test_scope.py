"""Exact foreign-platform scope must agree in full and module pytest lanes."""
import importlib.util
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
SYNC = 'tests/py/integration/test_file_refactor_sync_decisions.py::'
TRANSFER = 'tests/py/integration/test_file_refactor_transfer_primitives.py::'
NTFS = (
    *(SYNC + 'test_ntfs_completed_alias_is_proven_or_conflict[' + value + ']'
      for value in ('None', 'sha', 'casing', 'realpath')),
    SYNC + 'test_completed_alias_with_patches_has_no_anchor_receipt_and_keeps_casing',
    SYNC + 'test_parent_case_requires_rename_for_each_changed_segment',
    TRANSFER + 'test_directory_case_changes_actual_segments_and_inverse_bytes[chars-Chars]',
    TRANSFER + 'test_directory_case_changes_actual_segments_and_inverse_bytes[chars/items-Chars/Items]',
)
WINDOWS = (
    'tests/py/channels_t1/test_stale_endpoint_archive.py::'
    'test_win32_access_denied_treats_pid_as_live_fail_closed',
    'tests/py/channels_t1/test_stale_endpoint_archive.py::'
    'test_win32_wait_without_exit_proof_is_fail_closed',
    'tests/py/channels_t1/test_stale_endpoint_archive.py::'
    'test_exited_pid_with_retained_handle_does_not_block_startup',
    'tests/py/engine_cache/test_history_reference.py::'
    'test_history_corpus[history-023-busy-real-Windows-file]',
    'tests/py/live/test_browser_startup_latency.py::'
    'test_owned_browser_start_and_first_navigation[True]',
    'tests/py/live/test_browser_startup_latency.py::'
    'test_owned_browser_start_and_first_navigation[False]',
    'tests/py/live/test_server_launch_responsiveness.py::'
    'test_server_autostart_keeps_editor_responsive',
)


def runner():
    spec = importlib.util.spec_from_file_location('native_scope_runner', ROOT / 'tools/run_tests.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ntfs_scope_is_exact_and_portable_counterparts_are_never_deselected():
    from tools import native_test_scope as scope
    assert scope.NTFS_WINDOWS_CASES == NTFS
    assert scope.WINDOWS_CASES == (*WINDOWS, *NTFS)
    assert len(scope.WINDOWS_CASES) == len(set(scope.WINDOWS_CASES))
    linux, windows = scope.platform_exclusions('linux'), scope.platform_exclusions('win32')
    assert all('--deselect=' + node in linux for node in NTFS)
    assert not any(node in ' '.join(windows) for node in NTFS)
    assert not any(option == '--ignore=' + path.split('::')[0] for option in linux for path in NTFS)
    for platform in ('win32', 'linux'):
        excluded = ' '.join(scope.platform_exclusions(platform))
        assert 'test_real_host_sync_receipt_and_raw_inverse' not in excluded
        assert 'test_directory_case_requires_real_shared_identity' not in excluded
    quick = (ROOT / '.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:', 1)[0]
    for path in (SYNC, TRANSFER):
        assert '--test ' + path.removesuffix('::') in quick


def test_native_node_declarations_match_actual_collection(monkeypatch):
    monkeypatch.setenv('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    monkeypatch.delenv('PYTEST_ADDOPTS', raising=False)
    declared = (*WINDOWS, *NTFS)
    files = sorted({node.split('::', 1)[0] for node in declared})
    done = subprocess.run([sys.executable, '-B', '-m', 'pytest', '--collect-only', '-q',
                           '-o', 'addopts=', '--import-mode=importlib', *files],
                           cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=90)
    assert done.returncode == 0, done.stdout + done.stderr
    collected = done.stdout.splitlines()
    assert all(any(line == node or line.startswith(node + '[') for line in collected)
               for node in declared), done.stdout


@pytest.mark.parametrize('platform', ['win32', 'linux', 'darwin'])
@pytest.mark.parametrize('explicit', [False, True, 'iterator'])
def test_runner_applies_same_scope_once_and_keeps_strict_coverage(monkeypatch, platform, explicit):
    from tools import native_test_scope as scope
    gate = runner()
    expected = scope.platform_exclusions(platform) if platform in ('win32', 'linux') else []
    calls = []
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        report = Path(next(value.split('=', 1)[1] for value in argv if value.startswith('--junitxml=')))
        report.write_text('<testsuite><testcase classname="scope" name="selected"/></testsuite>', 'utf-8')
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    monkeypatch.setattr(gate, 'sys', SimpleNamespace(platform=platform, executable=sys.executable, stdout=sys.stdout))
    monkeypatch.setattr(gate, 'subprocess', SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setenv('PYTEST_ADDOPTS', '-k nothing_selected')
    extra = iter(expected) if explicit == 'iterator' else expected if explicit else ()
    assert gate.run_suite(['some_test.py'], extra=extra)[0] == 'ok'
    argv, kwargs = calls[0]
    assert all(argv.count(option) == 1 for option in expected)
    assert 'xfail_strict=true' in argv
    assert 'PYTEST_ADDOPTS' not in kwargs['env']
    assert kwargs['env']['PYTHONIOENCODING'] == 'utf-8'


def test_scope_deselecting_every_actual_child_case_cannot_pass(tmp_path, monkeypatch):
    from tools import native_test_scope as scope
    gate = runner()
    (tmp_path / 'test_native.py').write_text('def test_windows():\n    assert True\n', 'utf-8')
    monkeypatch.setattr(scope, 'WINDOWS_CASES', ('test_native.py::test_windows',))
    monkeypatch.setattr(gate, 'ROOT', tmp_path)
    monkeypatch.setattr(gate, 'sys', SimpleNamespace(platform='linux', executable=sys.executable, stdout=sys.stdout))
    monkeypatch.setenv('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    assert gate.run_suite(['test_native.py'])[0] == 'fail'


def test_full_profile_uses_the_identical_scope_owner():
    from tools import native_test_scope as scope
    spec = importlib.util.spec_from_file_location('native_scope_full_gate', ROOT / 'tools/verify.py')
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    assert gate.platform_exclusions is scope.platform_exclusions
    assert gate.WINDOWS_CASES is scope.WINDOWS_CASES
