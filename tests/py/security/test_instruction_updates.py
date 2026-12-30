"""Only published instructions can be replaced; the rest of AGENTS.md is private."""
import hashlib
import json
from pathlib import Path

import pytest

from python.formats import mcp_instructions as guide
from python.kernel.errors import AppError
from .test_project_instructions import setup, _interrupt, _save


ROOT = Path(__file__).resolve().parents[3]
FIRST = '48f6b60960caa59908790ddb388454292016ec8808c570a96c39b033264faf97'
SECOND = '94f3d5cc3fab0ec0ad386cb85bc31a4463ccc0e2a39125f5b409efe3dfc3fc2d'
THIRD = '8f48b8cacaf0a0f9c61edc1a13cf4ac4693941930f8d0513b06f78eccb4a1d1d'


def previous():
    block = guide.BLOCKS[0]
    assert hashlib.sha256(block.encode()).hexdigest() == FIRST
    return block


def legacy_marker(path, profile):
    key = hashlib.sha256(path.parent.as_posix().encode()).hexdigest()
    marker = profile / 'rebuild_state/cli/instructions' / key / 'seen'
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_bytes(b'1\n')


def test_published_block_and_mcp_initialize_are_one_template():
    from python.channels.mcp.server import McpServer
    result = McpServer(None).handle(dict(jsonrpc='2.0', id=1, method='initialize'))['result']
    assert result['instructions'].startswith(guide.PRIORITY+'\n\n')
    assert guide.PRIORITY in guide.BLOCK and 'inspect GDScript functions.' not in guide.PRIORITY
    for word in ('`ask`', 'Russian or English', 'C#', '.cs', 'overloads', 'declaration_path',
                 'function_context', 'format=full', 'res://', '`scene_deps`', '`verify`', 'graph=true',
                 'graph.complete', '`judge`', '`scenario`', '`observed`', 'unverified'):
        assert word in guide.PRIORITY
    assert (ROOT/'contract/mcp_instructions.md').read_bytes() == guide.BLOCK.encode()
    assert guide.BLOCKS[0] == previous() and guide.BLOCKS[-1] == guide.BLOCK
    assert hashlib.sha256(guide.BLOCKS[1].encode()).hexdigest() == SECOND
    assert hashlib.sha256(guide.BLOCKS[2].encode()).hexdigest() == THIRD
    assert hashlib.sha256(guide.BLOCK.encode()).hexdigest() == guide.REVISION
    assert len(set(guide.BLOCKS)) == len(guide.BLOCKS)
    assert all(len(json.dumps([old, guide.BLOCK]).encode()) < 7500 for old in guide.BLOCKS)


@pytest.mark.parametrize('newline', ['\n','\r\n','\r'])
@pytest.mark.parametrize('marked', [True, False])
@pytest.mark.parametrize('suffix', [b'', b'\r\n\n# private after\n'])
def test_versioned_offer_replaces_only_recognized_text(setup, newline, marked, suffix):
    path, call, profile = setup
    prefix = b'\xef\xbb\xbf# private local\n\r\n'
    old = previous().rstrip('\n') if marked else '\n'.join(previous().splitlines()[1:-1])
    old = old.replace('\n', newline)
    before = prefix + old.encode() + suffix
    path.write_bytes(before)
    legacy_marker(path, profile)
    plan = call('offer')
    assert plan['state'] == 'PREPARED' and not plan['create'] and not plan['claude']
    assert plan['previous'] == old and 'private' not in json.dumps(plan)
    assert plan['addition'] == guide.BLOCK.rstrip('\n').replace('\n', newline)
    assert path.read_bytes() == before
    with pytest.raises(AppError, match='подтверждение'):
        call('apply', plan)
    assert call('decline', plan)['state'] == 'REJECTED' and call('offer') == {'state':'SEEN'}
    assert path.read_bytes() == before
    retry = call()
    assert call('apply', retry, approved=True)['state'] == 'COMMITTED'
    assert path.read_bytes() == prefix + plan['addition'].encode() + suffix
    assert call('offer') == {'state':'SEEN'}
    installed = call()
    assert installed['state'] == 'INSTALLED' and installed['update']
    assert call('rollback', installed, approved=True)['state'] == 'ROLLED_BACK'
    assert path.read_bytes() == before and call('offer') == {'state':'SEEN'}


def test_previous_decision_does_not_reopen_declined_setup(setup):
    path, call, profile = setup
    legacy_marker(path, profile)
    assert call('offer') == {'state':'SEEN'} and not path.exists()
    assert not list(profile.rglob('*.jsonl'))
    assert call()['state'] == 'PREPARED'


@pytest.mark.parametrize('last', ['COMMITTED', 'EFFECT_INTENT', 'RECEIPT'])
def test_second_published_helper_then_new_guidance(setup, monkeypatch, last):
    path, call, profile = setup
    original = b'\xef\xbb\xbf# project\r\n' + previous().encode() + b'# after\n'
    path.write_bytes(original)
    with monkeypatch.context() as second:
        publish(second, guide.BLOCKS[:2])
        plan = call('offer')
        assert call('apply', plan, approved=True)['state'] == 'COMMITTED'
        assert call('offer') == {'state': 'SEEN'}
    installed = original.replace(previous().encode(), guide.BLOCKS[1].encode())
    assert path.read_bytes() == installed
    journal, rows = _interrupt(profile, last)
    assert rows[0]['detail']['action']['revision'] == SECOND
    _save(journal, rows)
    after_recovery = installed if last == 'COMMITTED' else original
    update = call('offer')
    assert update['state'] == 'PREPARED' and path.read_bytes() == after_recovery
    assert update['previous'] == guide.BLOCKS[int(last == 'COMMITTED')].rstrip('\n')
    assert 'graph=true' in update['addition'] and 'graph=true' not in update['previous']
    assert call('apply', update, approved=True)['state'] == 'COMMITTED'
    assert path.read_bytes() == original.replace(previous().encode(), guide.BLOCK.encode())
    assert call('rollback', call(), approved=True)['state'] == 'ROLLED_BACK'
    assert path.read_bytes() == after_recovery


def test_fenced_example_is_protected_and_closed_example_allows_real_section():
    prefix = '````md\n```\n'
    assert guide.proposal((prefix + previous() + '````').encode()).state == 'CUSTOM'
    prefix += '````\n'
    assert guide.proposal((prefix + previous()).encode()).after == (prefix + guide.BLOCK).encode()


def publish(monkeypatch, versions):
    from python.runtime import project_instructions
    from python.modules.assistant.write.operations import instructions
    revision = hashlib.sha256(versions[-1].encode()).hexdigest()
    monkeypatch.setattr(guide, 'BLOCKS', versions)
    for module in (guide, instructions, project_instructions):
        monkeypatch.setattr(module, 'REVISION', revision)


@pytest.mark.parametrize('decision', ['apply', 'decline'])
def test_next_change_reopens_only_updates_and_invalidates_previous_previews(setup, monkeypatch, decision):
    path, call, _ = setup
    path.write_bytes(previous().encode())
    old = call('offer')
    call(decision, old, approved=decision == 'apply')
    assert call('offer') == {'state':'SEEN'}
    before = path.read_bytes()
    future = guide.BLOCK.replace('For Godot project source and scenes', 'For game projects')
    publish(monkeypatch, guide.BLOCKS + (future,))
    next_plan = call('offer')
    assert next_plan['previous'].encode() == before.rstrip(b'\n')
    assert next_plan['addition'] == future.rstrip('\n')
    for command in ('apply', 'decline'):
        with pytest.raises(AppError) as error:
            call(command, old, approved=command == 'apply')
        assert error.value.kind == 'stale_plan' and path.read_bytes() == before
    call('apply', next_plan, approved=True)
    assert path.read_bytes() == future.encode() and call()['update']
    call('rollback', call(), approved=True)
    assert path.read_bytes() == before and call('offer') == {'state':'SEEN'}


@pytest.mark.parametrize('last', ['PREPARED', 'EFFECT_INTENT', 'RECEIPT', 'COMMITTED'])
def test_original_unversioned_journal_remains_recoverable(setup, monkeypatch, last):
    path, call, profile = setup
    before = b'\xef\xbb\xbf# local rules\r\n'
    path.write_bytes(before)
    # Recreate the original action shape and its exact digest, without a revision field.
    from python.modules.assistant.write.operations import instructions
    with monkeypatch.context() as initial:
        publish(initial, (previous(),))
        plan = call()
        assert plan['addition'] == '\r\n' + previous().replace('\n','\r\n')
        if last != 'PREPARED':
            # Only the pre-upgrade helper could have approved the original plan.
            initial.setattr(instructions, 'REVISION', None)
            call('apply', plan, approved=True)
    journal, rows = _interrupt(profile, last)
    assert 'revision' not in rows[0]['detail']['action']
    _save(journal, rows)
    if last == 'PREPARED':
        with pytest.raises(AppError) as exc:
            call('apply', plan, approved=True)
        assert exc.value.kind == 'stale_plan'
    elif last == 'COMMITTED':
        assert call('rollback', plan, approved=True)['state'] == 'ROLLED_BACK'
    else:
        assert call()['state'] == 'PREPARED'
        assert json.loads(journal.read_bytes().splitlines()[-1])['state'] == 'ROLLED_BACK'
    assert path.read_bytes() == before


def test_custom_or_ambiguous_body_never_receives_a_second_block(setup):
    path, call, profile = setup
    old = previous()
    visible = '\n'.join(old.splitlines()[1:-1])
    for text in (old.replace('`tree`', '`custom`'), visible.replace('`tree`', '`custom`'),
                 old.replace('MCP\n', 'MCP  \n'), visible+'\n'+visible, old+visible,
                 '    '+old, visible+' personal', old.replace('\n', '\r\n', 1)):
        path.write_bytes(text.encode())
        assert call()['state'] == 'CUSTOM'
        assert path.read_bytes() == text.encode()
    for damaged in (old+old, old+guide.END, old.replace(guide.START, '')):
        path.write_bytes(damaged.encode())
        with pytest.raises(AppError) as exc:
            call()
        assert exc.value.kind == 'conflict' and path.read_bytes() == damaged.encode()
    assert not list(profile.rglob('*.jsonl'))


@pytest.mark.parametrize('last', ('EFFECT_INTENT', 'RECEIPT'))
def test_interrupted_update_restores_previous_template_and_local_text(setup, last):
    path, call, profile = setup
    before = b'\xef\xbb\xbf# local\n' + previous().encode()
    path.write_bytes(before)
    plan = call()
    assert call('apply', plan, approved=True)['state'] == 'COMMITTED'
    journal, rows = _interrupt(profile, last)
    _save(journal, rows)
    assert call()['previous'].encode() == previous().rstrip().encode()
    assert path.read_bytes() == before
    assert json.loads(journal.read_bytes().splitlines()[-1])['state'] == 'ROLLED_BACK'


def test_update_checks_complete_bytes_on_apply_and_rollback(setup):
    path, call, _ = setup
    path.write_bytes(previous().encode())
    for command in ('apply', 'rollback'):
        plan = call()
        if command == 'rollback':
            call('apply', plan, approved=True)
        changed = path.read_bytes()+b'private\n'
        path.write_bytes(changed)
        with pytest.raises(AppError) as error:
            call(command, plan, approved=True)
        assert error.value.kind == ('stale_plan' if command == 'apply' else 'conflict')
        assert path.read_bytes() == changed
