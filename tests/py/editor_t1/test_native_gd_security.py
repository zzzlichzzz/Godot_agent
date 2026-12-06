"""Native sites are byte-position capability records, never a blanket allowance."""
from pathlib import Path
import pytest
from tools import security_audit as checker
SOURCE=Path(__file__).resolve().parents[3]
CASES=('agent_server_link.gd','agent_updater.gd')
PAIRS=(('agent_server_link.gd','agent_server_launch.gd'),
       ('agent_updater.gd','agent_update_launch.gd'))
@pytest.fixture
def mirror(tmp_path,monkeypatch):
    monkeypatch.setattr(checker,'ROOT',tmp_path)
    monkeypatch.setattr(checker,'GD_ROOTS',(tmp_path/'editor',tmp_path/'runtime'))
    # The reviewed background launch permission requires both exact sources.
    # Populate the complete proof, not an obsolete standalone predecessor.
    for pair in PAIRS:
        for name in pair:
            put(tmp_path,name,(SOURCE/'editor/native'/name).read_bytes())
    assert checker.check_gdscript()==[]
    return tmp_path
def put(root,name,data):
    path=root/'editor/native'/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);return path
@pytest.mark.parametrize('name',CASES)
def test_exact_inactive_native_sites_have_measured_permission(mirror,name):
    put(mirror,name,(SOURCE/'editor/native'/name).read_bytes())
    assert checker.check_gdscript()==[]
@pytest.mark.parametrize('name',CASES)
def test_added_native_forbidden_site_revokes_all_permission(mirror,name):
    put(mirror,name,(SOURCE/'editor/native'/name).read_bytes()+b'\nfunc new_effect():\n\tOS.execute("untrusted", [])\n')
    assert checker.check_gdscript()
@pytest.mark.parametrize('name',CASES)
def test_sibling_file_cannot_borrow_native_permission(mirror,name):
    put(mirror,'copy_'+name,(SOURCE/'editor/native'/name).read_bytes())
    assert checker.check_gdscript()
def test_native_CRLF_change_revokes_permission(mirror):
    data=(SOURCE/'editor/native/agent_server_link.gd').read_bytes();assert b'\r\n' in data
    put(mirror,'agent_server_link.gd',data.replace(b'\r\n',b'\n'))
    assert checker.check_gdscript()
def test_unrelated_GDScript_forbidden_sites_remain_closed(mirror):
    put(mirror,'unrelated.gd',b'extends Node\nfunc effect():\n\tOS.create_process("x", [])\n')
    assert checker.check_gdscript()

def test_non_effect_trailing_bytes_revoke_full_SHA_permission_independently(mirror):
    data=(SOURCE/'editor/native/agent_updater.gd').read_bytes()
    put(mirror,'agent_updater.gd',data+b'\n# No new forbidden sites or shifted positions.\n')
    assert checker.check_gdscript()


@pytest.mark.parametrize('pair',PAIRS)
@pytest.mark.parametrize('member',[0,1])
def test_missing_background_peer_revokes_remaining_source_permission(mirror,pair,member):
    (mirror/'editor/native'/pair[member]).unlink()
    remaining='SEC-05 editor/native/'+pair[1-member]+':'
    assert any(error.startswith(remaining) for error in checker.check_gdscript())


@pytest.mark.parametrize('pair',PAIRS)
@pytest.mark.parametrize('member',[0,1])
def test_changed_background_peer_revokes_both_source_permissions(mirror,pair,member):
    name=pair[member]
    put(mirror,name,(SOURCE/'editor/native'/name).read_bytes()+b'\n# Changed proof.\n')
    errors=checker.check_gdscript()
    for peer in pair:
        assert any(error.startswith('SEC-05 editor/native/'+peer+':') for error in errors)


def test_push_keeps_exact_background_permission_regressions():
    quick=(SOURCE/'.github/workflows/verification.yml').read_text('utf-8').split('  full-linux:',1)[0]
    assert '--test tests/py/editor_t1/test_native_gd_security.py\n' in quick
