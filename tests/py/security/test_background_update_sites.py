"""Off-thread launch keeps exact paired sources, fixed argv and child-only effects."""
from pathlib import Path

import pytest

from tools import security_audit
from tests.py.panel_tf.source_inputs import before_missing_updater


ROOT = Path(__file__).resolve().parents[3]
NAMES = ('agent_updater.gd', 'agent_update_launch.gd')


def test_reviewed_background_launch_passes_without_directory_exemptions():
    assert security_audit.check_gdscript() == []


def _sources(guarded):
    sources = {name: (ROOT/'editor/native'/name).read_bytes() for name in NAMES}
    if not guarded:
        sources[NAMES[0]] = before_missing_updater('editor/native/'+NAMES[0], sources[NAMES[0]])
    return sources


@pytest.mark.parametrize('guarded', [False, True], ids=['historical', 'missing-helper-guard'])
def test_each_exact_background_pair_retains_its_permission(tmp_path, monkeypatch, guarded):
    for filename, raw in _sources(guarded).items():
        target = tmp_path/'editor/native'/filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    monkeypatch.setattr(security_audit, 'ROOT', tmp_path)
    monkeypatch.setattr(security_audit, 'GD_ROOTS', [tmp_path/'editor'])
    assert security_audit.check_gdscript() == []


@pytest.mark.parametrize('guarded', [False, True], ids=['historical', 'missing-helper-guard'])
@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('mutation', ['comment', 'extra-site', 'argv', 'rename'])
def test_background_launch_permission_cannot_be_borrowed_or_extended(tmp_path, monkeypatch, guarded, name, mutation):
    for filename, raw in _sources(guarded).items():
        target = tmp_path/'editor/native'/filename
        target.parent.mkdir(parents=True, exist_ok=True)
        if filename == name:
            if mutation == 'comment':
                raw += b'\n# unreviewed\n'
            elif mutation == 'extra-site':
                raw += b'\nfunc injected(): OS.create_process("foreign", [])\n'
            elif mutation == 'argv':
                before, after = ((b'"--agent-update"', b'"--arbitrary"') if filename == NAMES[0]
                                 else (b'OS.kill(pid)', b'OS.kill(42)'))
                assert raw.count(before) == 1
                raw = raw.replace(before, after, 1)
            else:
                target = target.with_name('borrowed.gd')
        target.write_bytes(raw)
    monkeypatch.setattr(security_audit, 'ROOT', tmp_path)
    monkeypatch.setattr(security_audit, 'GD_ROOTS', [tmp_path/'editor'])
    failures = security_audit.check_gdscript()
    assert failures and all('SEC-05' in failure for failure in failures)
    # Breaking either member must also revoke the other member's permission.
    other = NAMES[1] if name == NAMES[0] else NAMES[0]
    assert any(other in failure for failure in failures)
