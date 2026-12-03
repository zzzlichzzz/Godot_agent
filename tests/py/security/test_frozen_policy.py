"""Onefile extraction is disposable, but confirmation is bound to the deployment."""
import json
from pathlib import Path

import pytest

from python.runtime import bootstrap, exe_binding


def physical(project):
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob('*') if p.is_file()}


def ok(agent, tool, args):
    answer = agent.call(tool, args)
    assert answer['ok'], answer
    return answer['result']


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    project = tmp_path/'temporary project с пробелом'
    addon = project/'addons/renamed Godot Agent'
    addon.mkdir(parents=True)
    (project/'marker.bin').write_bytes(b'unchanged\r\n\x00\xff')
    (addon/'owned.gd').write_bytes(b'extends Node\n')
    executable = addon/'python/dist/godot_agent_server.exe'
    state = tmp_path/'external-state'
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR', str(tmp_path/'external-config'))
    monkeypatch.setattr(exe_binding.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(exe_binding.sys, 'executable', str(executable))

    def start(extraction, **options):
        # PyInstaller resource paths change, the installed executable does not.
        monkeypatch.setattr(bootstrap, 'AGENT_DIR', str(tmp_path/extraction))
        return bootstrap.build_agent(project_root=options.pop('project_root', project),
                                     profile='test', state_dir=state, **options)

    return project, addon, state, start


def prepared(agent):
    return ok(agent, 'assistant_plan', {'action': {
        'action': 'create_file', 'path': 'res://created.txt', 'content': 'confirmed bytes\n'}})


def confirmed(agent, plan):
    return ok(agent, 'assistant_confirm', dict(plan_id=plan['plan_id'],
              digest=plan['digest'], approved=True))


def test_restart_rollback_survives_only_onefile_extraction_change(frozen):
    project, addon, state, start = frozen
    before = physical(project)
    first = start('_MEIfirst')
    plan = prepared(first)
    assert physical(project) == before
    journal = next(state.rglob(plan['plan_id']+'.jsonl'))
    row = json.loads(journal.read_text('utf-8').splitlines()[0])
    receipt = confirmed(first, plan)
    assert physical(project) == dict(before, **{'created.txt': b'confirmed bytes\n'})
    second = start('_MEIsecond')
    result = second.call('assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert result['ok'], result
    assert result['result']['state'] == 'ROLLED_BACK'
    assert physical(project) == before
    assert row['detail']['policy']['agent_dir'] == str(addon).replace('\\', '/').casefold()


@pytest.mark.parametrize('change', ['project', 'deployment', 'allow_addons', 'allow_self_edit'])
def test_restart_keeps_real_policy_change_denied(frozen, tmp_path, monkeypatch, change):
    project, _, _, start = frozen
    first = start('_MEIfirst')
    plan = prepared(first)
    receipt = confirmed(first, plan)
    before = physical(project)
    options = {}
    if change == 'project':
        other = tmp_path/'other-project'; other.mkdir()
        (other/'created.txt').write_bytes(b'foreign bytes\n')
        options['project_root'] = other
    elif change == 'deployment':
        monkeypatch.setattr(exe_binding.sys, 'executable', str(
            project/'addons/different-agent/python/dist/godot_agent_server.exe'))
    else:
        options[change] = True
    second = start('_MEIsecond', **options)
    answer = second.call('assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert not answer['ok'] and answer['kind'] == 'denied', answer
    assert physical(project) == before
    if change == 'project':
        assert physical(other) == {'created.txt': b'foreign bytes\n'}


def test_restart_does_not_grant_missing_approval_or_overwrite_later_edit(frozen):
    project, _, _, start = frozen
    first = start('_MEIfirst')
    plan = prepared(first)
    second = start('_MEIsecond')
    before = physical(project)
    answer = second.call('write_apply', dict(plan_id=plan['plan_id'], digest=plan['digest']))
    assert not answer['ok'] and answer['kind'] == 'denied'
    assert physical(project) == before
    receipt = confirmed(second, plan)
    (project/'created.txt').write_bytes(b'later independent bytes\n')
    before = physical(project)
    third = start('_MEIthird')
    answer = third.call('assistant_rollback', dict(plan_id=plan['plan_id'], entry_id=receipt['entry_id']))
    assert not answer['ok'] and answer['kind'] == 'conflict', answer
    assert physical(project) == before


def test_frozen_policy_protects_installed_addon_not_temporary_resources(frozen):
    project, _, _, start = frozen
    agent = start('_MEIresources', allow_addons=True)
    before = physical(project)
    answer = agent.call('read', {'path': 'res://addons/renamed Godot Agent/owned.gd'})
    assert not answer['ok'] and answer['kind'] == 'denied', answer
    assert physical(project) == before


@pytest.mark.parametrize('layout', ['onefile', 'onedir', 'candidate'])
def test_frozen_policy_root_uses_owned_executable_layout(tmp_path, monkeypatch, layout):
    root = tmp_path/'renamed addon с пробелом'
    suffix = {'onefile': 'python/dist/godot_agent_server.exe',
              'onedir': 'python/dist/godot_agent_server/godot_agent_server',
              'candidate': 'godot_agent_server.exe'}[layout]
    monkeypatch.setattr(exe_binding.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(exe_binding.sys, 'executable', str(root/suffix))
    assert exe_binding.policy_agent_dir(tmp_path/'_MEIresources') == str(root.resolve())


def test_source_policy_keeps_original_resource_root(tmp_path, monkeypatch):
    monkeypatch.setattr(exe_binding.sys, 'frozen', False, raising=False)
    root = tmp_path/'source-addon'
    assert exe_binding.policy_agent_dir(root) == str(root)
