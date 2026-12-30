"""Editor-only MCP setup: no arbitrary payload, no file effects without consent."""
import json
import os
from pathlib import Path

import pytest

from python.channels.mcp.server import McpServer
from python.kernel.errors import AppError


def test_initialize_prefers_the_available_mcp_tools():
    guide = McpServer(None).handle(dict(jsonrpc='2.0', id=1, method='initialize'))['result']['instructions']
    assert 'Godot Agent MCP first' in guide
    for name in ('tree', 'search', 'functions', 'usages', 'scene', 'read', 'grep', 'glob'):
        assert '`' + name + '`' in guide
    assert 'godot_agent.' not in guide and 'unavailable' in guide


@pytest.fixture
def setup(tmp_path):
    from python.runtime.project_instructions import run
    project = tmp_path / 'игра'
    addon = project / 'addons' / 'renamed'
    addon.mkdir(parents=True)
    state = tmp_path / 'profile'

    def invoke(command='preview', plan=None, *, approved=False):
        return run(project, addon, state, command, (plan or {}).get('plan_id', ''),
                   (plan or {}).get('digest', ''), approved, profile='test')

    return project / 'AGENTS.md', invoke, state


@pytest.mark.parametrize('before', [None, b'', b'original', b'\xef\xbb\xbf# private\r\nsecond\r\n',
                                    'Правила\n\n'.encode(), b'a\r\nb\nc'])
def test_only_append_after_confirmation_and_reverse_exact_bytes(setup, before):
    path, call, profile = setup
    if before is not None:
        path.write_bytes(before)
    other = path.with_name('CLAUDE.md')
    other.write_bytes(b'leave me alone')
    preview = call()
    assert preview['state'] == 'PREPARED' and preview['create'] == (before is None)
    assert preview['claude'] == (before is None)
    assert 'private' not in json.dumps(preview) and 'leave me' not in json.dumps(preview)
    assert 'Godot Agent MCP first' in preview['addition']
    assert (path.read_bytes() if path.exists() else None) == before
    for command in ('apply', 'rollback'):
        with pytest.raises(AppError, match='подтверждение'):
            call(command, preview)
    assert (path.read_bytes() if path.exists() else None) == before
    assert call('apply', preview, approved=True)['state'] == 'COMMITTED'
    expected = (before or b'') + preview['addition'].encode()
    assert path.read_bytes() == expected
    if before and b'\r\n' in before:
        assert '\n' not in preview['addition'].replace('\r\n', '')
    journal, = profile.rglob('*.jsonl')
    states = [json.loads(line)['state'] for line in journal.read_text('utf-8').splitlines()]
    assert states.index('PREPARED') < states.index('USER_CONFIRMED') < states.index('EFFECT_INTENT')
    assert states.index('EFFECT_INTENT') < states.index('RECEIPT') < states.index('COMMITTED')
    installed = call()
    assert installed['state'] == 'INSTALLED' and installed['plan_id'] == preview['plan_id']
    with pytest.raises(AppError):
        call('apply', preview, approved=True)
    assert path.read_bytes() == expected
    assert call('rollback', installed, approved=True)['state'] == 'ROLLED_BACK'
    assert (path.read_bytes() if path.exists() else None) == before
    assert other.read_bytes() == b'leave me alone'


def test_unknown_instruction_command_cannot_dispatch_a_tool(setup):
    path, call, _ = setup
    plan = call()
    with pytest.raises(AppError) as error:
        call('write_apply', plan, approved=True)
    assert error.value.kind == 'invalid_input' and not path.exists()


def test_only_fixed_calls_use_the_normal_dispatcher(setup, monkeypatch):
    from python.protocol.dispatch import Dispatcher
    from python.runtime import module_loader
    path, invoke, _ = setup
    calls = []
    dispatch = Dispatcher.call

    def observe(self, name, args):
        calls.append(name)
        with pytest.raises(AppError) as denied:
            dispatch(self, 'assistant_turn', dict(text='never sent'))
        assert denied.value.kind == 'unknown_tool'
        with pytest.raises(AppError) as invalid:
            dispatch(self, name, dict(args, extra=True))
        assert invalid.value.kind == 'invalid_input'
        return dispatch(self, name, args)

    monkeypatch.setattr(Dispatcher, 'call', observe)
    plan = invoke()
    assert calls == [] and not path.exists()
    assert invoke('apply', plan, approved=True)['state'] == 'COMMITTED'
    assert invoke('rollback', plan, approved=True)['state'] == 'ROLLED_BACK'
    assert calls == ['assistant_confirm', 'write_apply', 'assistant_rollback', 'write_rollback']
    assert not path.exists()
    monkeypatch.setattr(module_loader, 'load_one', lambda path: None)
    with pytest.raises(AppError) as missing:
        invoke()
    assert missing.value.kind == 'unavailable' and not path.exists()


def test_decline_and_stale_or_foreign_confirmation(setup):
    path, call, _ = setup
    first = call()
    assert call('decline', first)['state'] == 'REJECTED'
    for bad in (first, dict(first, plan_id='../other'), dict(first, digest='0' * 64)):
        with pytest.raises(AppError):
            call('apply', bad, approved=True)
    assert not path.exists()
    for _ in range(2):
        preview = call()
        path.write_bytes(path.read_bytes() + b'!' if path.exists() else b'new')
        with pytest.raises(AppError) as error:
            call('apply', preview, approved=True)
        assert error.value.kind == 'stale_plan'
    assert path.read_bytes() == b'new!'


def test_modified_block_and_later_edits_are_never_overwritten(setup):
    path, call, _ = setup
    preview = call()
    call('apply', preview, approved=True)
    edited = path.read_bytes().replace(b'`tree`', b'`custom`') + b'\nmy other rules'
    path.write_bytes(edited)
    assert call()['state'] == 'CUSTOM'
    with pytest.raises(AppError) as failure:
        call('rollback', preview, approved=True)
    assert failure.value.kind == 'conflict' and path.read_bytes() == edited


def test_replacement_and_undo_keep_current_file_permissions(setup):
    path, call, _ = setup
    original = b'\xef\xbb\xbf# Project rules\r\n'
    path.write_bytes(original)
    if os.name == 'posix':
        path.chmod(0o640)
    before = path.stat().st_mode
    plan = call()
    assert call('apply', plan, approved=True)['state'] == 'COMMITTED'
    assert path.stat().st_mode == before
    if os.name == 'posix':
        path.chmod(0o600)  # A later restriction belongs to the user, including on undo.
    restricted = path.stat().st_mode
    assert call('rollback', plan, approved=True)['state'] == 'ROLLED_BACK'
    assert path.read_bytes() == original and path.stat().st_mode == restricted


@pytest.mark.parametrize('data', [b'\xff\xfeA', b'hi\x00x', b'<!-- godot-agent:mcp:start -->',
                                  b'<!-- godot-agent:mcp:end -->', b'<!-- GODOT-AGENT:MCP:start'])
def test_ambiguous_or_damaged_text_does_not_get_a_plan(setup, data):
    path, call, profile = setup
    path.write_bytes(data)
    with pytest.raises(AppError):
        call()
    assert path.read_bytes() == data and not list(profile.rglob('*.jsonl'))


def test_link_and_directory_are_not_writable_files(setup):
    path, call, _ = setup
    path.mkdir()
    with pytest.raises(AppError):
        call()
    path.rmdir()
    outside = path.parents[1] / 'private'
    outside.write_bytes(b'untouched')
    preview = call()
    os.link(outside, path)
    for command in ('preview', 'apply'):
        with pytest.raises(AppError):
            call(command, preview if command == 'apply' else None, approved=command == 'apply')
    assert outside.read_bytes() == b'untouched' and path.samefile(outside)


def test_linked_setup_state_cannot_redirect_the_journal_into_the_project(setup):
    from tests.path_links import create_directory_link, remove_directory_link
    path, call, state = setup
    link = state / 'rebuild_state/cli/instructions'
    link.parent.mkdir(parents=True)
    create_directory_link(path.parent, link)
    try:
        with pytest.raises(AppError) as error:
            call('offer')
        assert error.value.kind == 'denied'
        assert not path.exists() and not list(path.parent.rglob('*.jsonl'))
    finally:
        remove_directory_link(link)


def test_automatic_choice_is_per_project_and_manual_retry_stays_available(setup):
    from python.runtime.project_instructions import run
    path, call, state = setup
    first = call('offer')
    path.with_name('CLAUDE.md').write_bytes(b'old')
    with pytest.raises(AppError) as error:
        call('apply', first, approved=True)
    assert error.value.kind == 'stale_plan' and not path.exists()
    second = call('offer')
    assert second['claude'] and second['digest'] != first['digest']
    assert call('decline', second)['state'] == 'REJECTED'
    assert call('offer') == {'state': 'SEEN'}
    assert call()['state'] == 'PREPARED' and not path.exists()
    other = path.parents[1] / 'second'
    addon = other / 'addons/agent'
    addon.mkdir(parents=True)
    assert run(other, addon, state, 'offer', profile='test')['state'] == 'PREPARED'


def test_busy_panel_refuses_setup_before_any_project_effect(setup):
    from python.substrate.store.lock import FileLock
    path, call, state = setup
    plan = call()
    with FileLock(state / 'rebuild_state/cli'):
        for command in ('preview', 'apply'):
            with pytest.raises(AppError) as error:
                call(command, plan if command == 'apply' else None, approved=command == 'apply')
            assert error.value.kind == 'conflict' and not path.exists()
    assert call('apply', plan, approved=True)['state'] == 'COMMITTED'


def _interrupt(profile, last):
    journal, = profile.rglob('*.jsonl')
    rows = [json.loads(line) for line in journal.read_text('utf-8').splitlines()]
    return journal, rows[:1 + next(i for i, row in enumerate(rows) if row['state'] == last)]


def _save(journal, rows):
    journal.write_bytes(b''.join(json.dumps(row).encode() + b'\n' for row in rows))


@pytest.mark.parametrize('last', ('EFFECT_INTENT', 'RECEIPT'))
@pytest.mark.parametrize('before', [None, b'\xef\xbb\xbflocal\r\n'])
def test_interrupted_write_recovers_only_the_approved_change(setup, before, last):
    path, call, state = setup
    if before is not None:
        path.write_bytes(before)
    plan = call()
    call('apply', plan, approved=True)
    journal, rows = _interrupt(state, last)
    _save(journal, rows)
    assert call()['state'] == 'PREPARED'
    assert (path.read_bytes() if path.exists() else None) == before
    assert json.loads(journal.read_bytes().splitlines()[-1])['state'] == 'ROLLED_BACK'


@pytest.mark.parametrize('change', ['target', 'receipt', 'confirmation', 'entry', 'backup', 'user'])
def test_recovery_rejects_unrelated_receipts_and_changed_bytes(setup, change):
    path, call, state = setup
    path.write_bytes(b'existing')
    plan = call()
    call('apply', plan, approved=True)
    journal, rows = _interrupt(state, 'RECEIPT')
    if change == 'target':
        rows[0]['plan']['steps'][0]['target'] = 'res://other.md'
    elif change == 'receipt':
        rows[-1]['receipt']['step_id'] = 'res://other.md'
    elif change == 'confirmation':
        rows = [row for row in rows if row['state'] != 'USER_CONFIRMED']
    elif change == 'entry':
        rows[-1]['entry_id'] = 'plan_000000000000#1'
    elif change == 'backup':
        next(state.rglob('1.bin')).write_bytes(b'changed backup')
    else:
        path.write_bytes(b'edited by owner')
    _save(journal, rows)
    before = path.read_bytes()
    with pytest.raises(AppError):
        call()
    assert path.read_bytes() == before and not path.with_name('other.md').exists()


@pytest.mark.parametrize('mutation', ['extra', 'argv', 'executable', 'rename'])
def test_only_the_fixed_editor_launch_has_permission(tmp_path, monkeypatch, mutation):
    from tools import security_audit
    name = 'editor/native/agent_instructions.gd'
    raw = (Path(__file__).resolve().parents[3] / name).read_bytes()
    assert raw.count(b'OS.create_process(executable, args, false)') == 1
    assert raw.count(b'"--agent-instructions"') == 1
    target = tmp_path / name
    target.parent.mkdir(parents=True)
    target.write_bytes(raw)
    monkeypatch.setattr(security_audit, 'ROOT', tmp_path)
    monkeypatch.setattr(security_audit, 'GD_ROOTS', (tmp_path / 'editor',))
    assert security_audit.check_gdscript() == []
    if mutation == 'rename':
        target.rename(target.with_name('copy.gd'))
    elif mutation == 'extra':
        target.write_bytes(raw + b'\nfunc extra(): OS.create_process("other", [])\n')
    elif mutation == 'argv':
        target.write_bytes(raw.replace(b'--agent-instructions', b'--other'))
    else:
        target.write_bytes(raw.replace(b'python/dist/godot_agent_server', b'other'))
    assert any('SEC-05' in issue for issue in security_audit.check_gdscript())
