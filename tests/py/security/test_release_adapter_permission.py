"""ADR-0104 network permission is exact bytes, never a folder exemption."""
from pathlib import Path
from tools import security_audit as checker

ROOT = Path(__file__).resolve().parents[3]


def test_release_adapter_permission_refuses_drift_and_sibling(tmp_path, monkeypatch):
    source = ROOT / 'python/substrate/deployment/releases.py'
    target = tmp_path / 'python/substrate/deployment/releases.py'
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    monkeypatch.setattr(checker, 'ROOT', tmp_path)
    monkeypatch.setattr(checker, 'PY', tmp_path / 'python')
    assert checker.check_network_imports() == []
    target.write_bytes(source.read_bytes() + b'\n# drift\n')
    assert checker.check_network_imports()
    target.unlink()
    target.with_name('copy.py').write_bytes(source.read_bytes())
    assert checker.check_network_imports()
