"""Animation AI integration tests through the real module/port boundary."""
import copy
from contextlib import contextmanager

import pytest

from python.kernel.errors import AppError
from tests.py.integration.test_modeling_workspace import assembled


@contextmanager
def animation_scope(tmp_path):
    agent, ports = assembled(tmp_path)
    with ports['animation_manual'].grant():
        identity = agent.call('graphics_animation', dict(action='new', request_id='new', chat_id='artist',
            name='Sonic', width=8, height=8))['result']['identity']
        context = agent.call('graphics_animation', dict(action='ai_context', identity=identity))['result']
    scope = dict(ticket_id='animation-ticket', draft_id='animation-draft', context=context,
                 transport='panel', recipient=dict(kind='local-test'))
    with ports['animation_ai_authority'].approve(scope), ports['animation_ai_authority'].grant('artist'):
        yield agent, ports, identity


def call(agent, identity, command, request, **extra):
    answer = agent.call('graphics_animation_ai', dict(command=command, identity=identity,
        draft_id='animation-draft', request_id=request, **extra))
    assert answer['ok'], answer
    return answer['result']


def test_animation_ai_read_is_bounded_and_batch_revision_is_explicit(tmp_path):
    with animation_scope(tmp_path) as (agent, ports, identity):
        created = call(agent, identity, 'draft_create', 'create',
                       plan=dict(loop=True, frames=[dict(id='frame_1', name='Idle', duration_ms=100)]))
        assert created['revision'] == 0 and created['seen_frames'] == []
        read = call(agent, identity, 'draft_read', 'read')
        assert 'frames' not in read and read['timeline']['frames'][0]['id'] == 'frame_1'
        changed = call(agent, identity, 'draft_batch', 'draw', expected_revision=0, operations=[
            dict(op='frame_edit', frame='frame_1', operations=[
                dict(op='runs', layer='layer_1', runs=[[3, 2, 5]], color=[0, 120, 255, 255])])])
        assert changed['revision'] == 1 and changed['seen_frames'] == []
        preview = call(agent, identity, 'draft_preview', 'preview',
                       query=dict(view='frame', frame='frame_1', scale=1))
        assert preview['inspected_frames'] == ['frame_1']
        assert ports['animation_store'].load(identity['document_id'])['dirty'] is False


def test_animation_ai_rejects_duplicate_create_and_stale_batch_without_mutation(tmp_path):
    with animation_scope(tmp_path) as (agent, ports, identity):
        plan = dict(loop=True, frames=[dict(id='frame_1', name='Idle', duration_ms=100)])
        first = call(agent, identity, 'draft_create', 'create', plan=plan)
        assert first['status'] == 'open'
        duplicate = agent.call('graphics_animation_ai', dict(command='draft_create', identity=identity,
            draft_id='animation-draft', request_id='different', plan=plan))
        assert duplicate['kind'] == 'conflict'
        before = copy.deepcopy(ports['animation_drafts'].load('animation-draft'))
        stale = agent.call('graphics_animation_ai', dict(command='draft_batch', identity=identity,
            draft_id='animation-draft', request_id='stale', expected_revision=4,
            operations=[dict(op='frame_set', frame='frame_1', changes={'name': 'Wrong'})]))
        assert stale['kind'] == 'stale_plan'
        assert ports['animation_drafts'].load('animation-draft') == before


@pytest.mark.parametrize('bad', [None, [], {'command': []}])
def test_animation_ai_malformed_command_is_typed_error(bad):
    from python.modules.graphics.animation.ai import validate_args
    with pytest.raises(AppError):
        validate_args(bad)
