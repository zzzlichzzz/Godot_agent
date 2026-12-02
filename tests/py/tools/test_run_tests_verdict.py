"""R-18: pytest exit zero alone is not proof of mandatory coverage."""

import importlib.util
import io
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
