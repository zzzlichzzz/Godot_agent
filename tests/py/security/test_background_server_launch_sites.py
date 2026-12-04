"""Packaged-server OS effects require both exact reviewed launch sources."""
from pathlib import Path

import pytest

from tools import security_audit


ROOT = Path(__file__).resolve().parents[3]
NAMES = ('agent_server_link.gd', 'agent_server_launch.gd')


def test_reviewed_server_launch_pair_passes_without_directory_exemptions():
    assert security_audit.check_gdscript() == []


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('mutation', ['comment', 'extra-site', 'argv', 'rename'])
def test_server_launch_permission_cannot_be_borrowed_or_extended(tmp_path, monkeypatch, name, mutation):
    for filename in NAMES:
        target = tmp_path/'editor/native'/filename
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = (ROOT/'editor/native'/filename).read_bytes()
        if filename == name:
            if mutation == 'comment':
                raw += b'\n# unreviewed\n'
            elif mutation == 'extra-site':
                raw += b'\nfunc injected(): OS.create_process("foreign", [])\n'
            elif mutation == 'argv':
                before, after = ((b'OS.create_process(executable, args, true)',
                                  b'OS.create_process(executable, args, false)')
                    if filename == NAMES[0] else (b'args.append("--godot-bin")',
                                                   b'args.append("--unreviewed")'))
                assert raw.count(before) == 1
                raw = raw.replace(before, after, 1)
            else:
                target = target.with_name('borrowed.gd')
        target.write_bytes(raw)
    monkeypatch.setattr(security_audit, 'ROOT', tmp_path)
    monkeypatch.setattr(security_audit, 'GD_ROOTS', [tmp_path/'editor'])
    failures = security_audit.check_gdscript()
    assert failures and all('SEC-05' in failure for failure in failures)
    other = NAMES[1] if name == NAMES[0] else NAMES[0]
    assert any(other in failure for failure in failures)
