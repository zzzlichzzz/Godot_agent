"""R-18: pytest exit zero alone is not proof of mandatory coverage."""

import importlib.util
import io
import os
from pathlib import Path
from types import SimpleNamespace

import pytest


def load_gate():
    path = Path(__file__).resolve().parents[3] / 'tools' / 'run_tests.py'
    spec = importlib.util.spec_from_file_location('run_tests_gate', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('case', ['<testcase><skipped/></testcase>', ''])
def test_exit_zero_with_missing_coverage_is_not_green(monkeypatch, case):
    gate = load_gate()

    def pytest_run(argv, **kwargs):
        for arg in argv:
            if arg.startswith('--junitxml='):
                Path(arg.split('=', 1)[1]).write_text(
                    '<testsuites><testsuite>' + case + '</testsuite></testsuites>',
                    encoding='utf-8')
        return SimpleNamespace(returncode=0, stdout='pytest exited zero', stderr='')

    monkeypatch.setattr(gate.subprocess, 'run', pytest_run)
    assert gate.main(['run_tests.py', 'tests/example.py']) != 0


@pytest.mark.parametrize('xml,code,status', [
    ('<testsuites><testsuite><testcase/></testsuite></testsuites>', 0, 'ok'),
    ('<testsuite><testcase/></testsuite>', 0, 'ok'),
    ('<not-junit><testcase/></not-junit>', 0, 'fail'),
    ('<testsuites><testcase/></testsuites>', 0, 'fail'),
    ('<testsuites><testsuite><testcase><skipped type="pytest.xfail"/></testcase></testsuite></testsuites>', 0, 'needs_live'),
    ('<testsuites><testsuite><testcase><failure/></testcase></testsuite></testsuites>', 0, 'fail'),
    ('<testsuites><testsuite><testcase><error/></testcase></testsuite></testsuites>', 0, 'fail'),
    ('<testsuites><testsuite><testcase/></testsuite></testsuites>', 1, 'fail'),
    ('<testsuites/>', 0, 'fail'), ('<broken', 0, 'fail'),
])
def test_junit_is_required_and_interpreted_fail_closed(tmp_path, xml, code, status):
    gate = load_gate()
    report = tmp_path / 'tests.xml'
    report.write_text(xml, encoding='utf-8')
    assert gate.junit_verdict(report, code)[0] == status


def test_missing_junit_is_not_green(tmp_path):
    assert load_gate().junit_verdict(tmp_path / 'missing.xml', 0)[0] == 'fail'


@pytest.mark.parametrize('body,status', [
    ('assert True', 'ok'), ('import pytest; pytest.skip("missing engine")', 'needs_live'),
    ('assert False', 'fail'),
])
def test_real_pytest_process_obeys_coverage_verdict(tmp_path, monkeypatch, body, status):
    gate = load_gate()
    # The synthetic suite is its own project, not a checkout child. Keeping
    # pytest rooted here also avoids scanning unrelated shared-temp siblings.
    monkeypatch.setattr(gate, 'ROOT', tmp_path)
    path = tmp_path / 'test_example.py'
    path.write_text('def test_example(pytestconfig):\n    assert str(pytestconfig.rootpath) == ' +
                    repr(str(tmp_path)) + '\n    ' + body + '\n', encoding='utf-8')
    monkeypatch.setenv('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    monkeypatch.setenv('PYTEST_ADDOPTS', '-k nothing_selected')
    assert gate.run_suite([path])[0] == status


def test_disposable_offline_profile_is_child_local_and_keeps_native_tools(tmp_path, monkeypatch):
    gate = load_gate()
    monkeypatch.setattr(gate, 'ROOT', tmp_path)
    monkeypatch.setenv('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    monkeypatch.setenv('GODOT_AGENT_GODOT_BIN', 'pinned-editor')
    monkeypatch.setenv('GODOT_AGENT_TEST_SERVER_EXE', 'pinned-server')
    monkeypatch.setenv('GODOT_AGENT_STATE_DIR', 'shared-state')
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', 'shared-config')
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', 'shared-bridge')
    parent = os.environ.copy()
    path = tmp_path / 'test_profile.py'
    path.write_text('''import os, tempfile
from pathlib import Path

def test_profile(tmp_path):
    work = tmp_path.parent.parent
    assert Path.home().is_relative_to(work)
    assert Path(tempfile.gettempdir()).is_relative_to(work)
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR",
                 "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME", "DOTNET_CLI_HOME"):
        value = Path(os.environ[name])
        assert value.is_dir() and value.is_relative_to(work)
    assert all(k not in os.environ for k in ("GODOT_AGENT_STATE_DIR", "GODOT_AGENT_CONFIG_DIR",
                                            "GODOT_AGENT_MCP_EDITOR_STATE"))
    assert os.environ["GODOT_AGENT_GODOT_BIN"] == "pinned-editor"
    assert os.environ["GODOT_AGENT_TEST_SERVER_EXE"] == "pinned-server"
    Path("profile.txt").write_text(str(work), encoding="utf-8")
''', encoding='utf-8')
    assert gate.run_suite([path], isolated_profile=True)[0] == 'ok'
    assert not Path((tmp_path / 'profile.txt').read_text('utf-8')).exists()
    assert os.environ.copy() == parent


@pytest.mark.parametrize('returncode,child,expected', [
    (0, '', 'ok'), (0, '<skipped/>', 'needs_live'), (1, '<failure/>', 'fail'),
])
def test_legacy_console_never_hides_the_pytest_verdict(monkeypatch, returncode, child, expected):
    gate = load_gate()
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding='cp1251', errors='strict')
    monkeypatch.setattr(gate.sys, 'stdout', console)

    def pytest_run(argv, **kwargs):
        report = next(arg.split('=', 1)[1] for arg in argv if arg.startswith('--junitxml='))
        Path(report).write_text('<testsuites><testsuite><testcase>' + child +
                                '</testcase></testsuite></testsuites>', encoding='utf-8')
        return SimpleNamespace(returncode=returncode, stdout='Проверка 🌿\n', stderr='Ошибка 🧪\n')

    monkeypatch.setattr(gate.subprocess, 'run', pytest_run)
    assert gate.run_suite(['test_fixture.py'])[0] == expected
    console.flush()
    output = raw.getvalue().decode('cp1251')
    assert 'Проверка \\U0001f33f' in output
    assert ('Ошибка \\U0001f9ea' in output) == (expected != 'ok')
