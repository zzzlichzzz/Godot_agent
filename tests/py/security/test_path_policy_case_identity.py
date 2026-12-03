"""Reserved names retain capabilities through actual host casing and MCP calls."""
import os

import pytest

from python.kernel.paths import PathPolicy
from tests.py.security.test_mcp_request_boundary import call
from tests.py.transfer_t1.test_write import client, physical


FLAGS = [(False, False), (True, False), (False, True), (True, True)]


def policy(tmp_path, flags):
    project = tmp_path / 'project'
    agent = project / 'Addons' / 'RenamedWrapper' / 'core'
    agent.mkdir(parents=True)
    return PathPolicy(project, *flags, agent_dir=agent), project, agent


@pytest.mark.parametrize('flags', FLAGS)
@pytest.mark.parametrize('spelling', ['addons', 'Addons', 'ADDONS'])
def test_other_addon_casing_requires_its_own_capability(tmp_path, flags, spelling):
    value, _, _ = policy(tmp_path, flags)
    assert value.is_addon(spelling + '/other/file.gd')
    assert value.can_read(spelling + '/other/file.gd') is flags[0]
    assert value.can_read(spelling) is flags[0]


@pytest.mark.parametrize('flags', FLAGS)
@pytest.mark.parametrize('spelling', ['.agent_history', '.AGENT_HISTORY', '.AgEnT_HiStOrY'])
def test_history_casing_is_never_granted_by_either_capability(tmp_path, flags, spelling):
    value, _, _ = policy(tmp_path, flags)
    assert value.is_history(spelling + '/secret.gd')
    assert not value.can_read(spelling + '/secret.gd')
    assert not value.can_read(spelling)


@pytest.mark.parametrize('spelling', ['addons', 'Addons', 'ADDONS'])
def test_unknown_agent_root_remains_fail_closed_with_both_flags(tmp_path, spelling):
    value = PathPolicy(tmp_path, allow_addons=True, allow_self_edit=True)
    assert not value.can_read(spelling + '/other/file.gd')


@pytest.mark.parametrize('flags', FLAGS)
@pytest.mark.parametrize('spelling', ['addons/renamedwrapper/CORE', 'ADDONS/RENAMEDWRAPPER/core'])
def test_agent_case_identity_uses_the_real_host_without_cross_grant(tmp_path, flags, spelling):
    value, project, agent = policy(tmp_path, flags)
    original = agent / 'private.gd'
    original.write_bytes(b'private agent bytes\r\n')
    relative = spelling + '/private.gd'
    alternate = project / relative
    same = alternate.exists() and os.path.samefile(original, alternate)
    before = physical(project)
    assert value.is_agent(relative) is same
    assert value.can_read(relative) is (flags[1] if same else flags[0])
    assert physical(project) == before


@pytest.mark.parametrize('path', ['AddonsBackup/public.gd', '.AGENT_HISTORY_BACKUP/public.gd',
                                 'scripts/Addons/public.gd', 'scripts/.agent_history/public.gd'])
def test_reserved_checks_do_not_capture_unrelated_components(tmp_path, path):
    value = PathPolicy(tmp_path)
    assert value.can_read(path)


@pytest.mark.parametrize('spelling', ['addons', 'Addons', 'ADDONS',
                                    '.agent_history', '.AGENT_HISTORY', '.AgEnT_HiStOrY'])
def test_real_cli_mcp_read_and_search_deny_reserved_casing_without_effects(client, spelling):
    agent, project, _ = client
    marker = 'case_policy_probe_4127'
    (project / 'hero.gd').write_bytes(('extends Node\nfunc ' + marker + '():\n    pass\n').encode())
    hidden = project / spelling / 'other' / 'hidden.gd'
    hidden.parent.mkdir(parents=True)
    hidden.write_bytes(('extends Node\nfunc ' + marker + '():\n    pass # private\n').encode())
    before = physical(project)
    directories = sorted(p.relative_to(project).as_posix() for p in project.rglob('*') if p.is_dir())
    read = call(agent, 'read', {'path': 'res://' + spelling + '/other/hidden.gd'})
    search = call(agent, 'search', {'query': marker})
    assert physical(project) == before
    assert sorted(p.relative_to(project).as_posix() for p in project.rglob('*') if p.is_dir()) == directories
    assert not read['ok'] and read['kind'] == 'denied', (read, search)
    assert search['ok'], search
    assert {row['path'] for row in search['result']['matches']} == {'res://hero.gd'}, search
