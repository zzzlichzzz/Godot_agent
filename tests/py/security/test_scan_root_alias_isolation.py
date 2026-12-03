"""Root-alias checks own their registration generation, not a prior replay's."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET


def test_root_alias_checks_isolate_and_restore_a_foreign_legacy_parent(tmp_path):
    root = Path(__file__).resolve().parents[3]
    report = tmp_path / 'root-alias.xml'
    script = textwrap.dedent('''\
        import sys
        from types import ModuleType
        import pytest

        foreign = ModuleType('minilich')
        marker = object()
        foreign.marker = marker
        sys.modules['minilich'] = foreign
        before = dict(vars(foreign))
        result = pytest.main([
            'tests/py/security/test_scan_root_aliases.py', '-q',
            '--junitxml=' + sys.argv[1],
        ])
        assert sys.modules['minilich'] is foreign
        assert vars(foreign) == before and foreign.marker is marker
        raise SystemExit(result)
    ''')
    environment = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
                       PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    result = subprocess.run(
        [sys.executable, '-B', '-c', script, str(report)], cwd=root,
        env=environment, capture_output=True, text=True, encoding='utf-8',
        timeout=120, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    cases = ET.parse(report).findall('.//testcase')
    expected = {
        f'{name}[{kind}]'
        for name in ('test_scan_context_recognizes_only_proven_root_aliases',
                     'test_genuine_root_alias_search_preserves_policy_and_bytes',
                     'test_root_alias_cache_needs_no_per_entry_realpath')
        for kind in ('root', 'ancestor')
    }
    checked = [case for case in cases if case.attrib['name'] in expected]
    assert {case.attrib['name'] for case in checked} == expected
    assert len(checked) == 6
    assert all(len(case) == 0 or all(child.tag == 'properties' for child in case)
               for case in checked)
