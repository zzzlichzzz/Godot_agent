"""Animation export uses the existing byte-oriented publication funnel."""
from base64 import b64decode

from python.formats.png import decode
from tests.py.integration.test_modeling_workspace import assembled


def invoke(agent, ports, **args):
    with ports['animation_manual'].grant():
        answer = agent.call('graphics_animation', args)
    assert answer['ok'], answer
    return answer['result']


def prepare(tmp_path):
    agent, ports = assembled(tmp_path)
    created = invoke(agent, ports, action='new', request_id='new', chat_id='artist',
                     name='Sonic loop', width=8, height=8)
    identity = created['identity']
    edited = invoke(agent, ports, action='batch', identity=identity, expected_revision=0,
                    request_id='draw', operations=[
                        {'op': 'frame_edit', 'frame': 'frame_1', 'operations': [
                            {'op': 'runs', 'layer': 'layer_1', 'runs': [[1, 1, 3]],
                             'color': [255, 40, 20, 255]}]},
                        {'op': 'frame_duplicate', 'frame': 'frame_1', 'id': 'frame_2', 'name': 'Step'},
                        {'op': 'frame_edit', 'frame': 'frame_2', 'operations': [
                            {'op': 'runs', 'layer': 'layer_1', 'runs': [[6, 4, 6]],
                             'color': [20, 100, 255, 255]}]},
                    ])
    assert edited['revision'] == 1 and edited['frames'] == 2
    plan = invoke(agent, ports, action='publish_prepare', identity=identity, expected_revision=1,
                  request_id='save', path='res://art/sonic.gaanimation.json')
    return agent, ports, identity, plan


def page(agent, ports, identity, plan, path):
    return invoke(agent, ports, action='publish_preview', identity=identity,
                  plan_id=plan['plan_id'], digest=plan['digest'], path=path,
                  side='after', offset=0, limit=32768)


def test_animation_bundle_preview_refusal_commit_and_exact_atlas(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    assert len(plan['files']) == 4 and not (tmp_path / 'project' / 'art').exists()
    after = {}
    for item in plan['files']:
        after[item['path']] = b64decode(page(agent, ports, identity, plan, item['path'])['bytes_b64'])
    width, height, pixels = decode(after['res://art/sonic.png'])
    assert (width, height) == (16, 8)
    assert pixels[(1 * 16 + 1) * 4:(1 * 16 + 2) * 4] == bytes([255, 40, 20, 255])
    assert pixels[(6 * 16 + 8 + 6) * 4:(6 * 16 + 8 + 7) * 4] == bytes([20, 100, 255, 255])
    assert b'SpriteFrames' in after['res://art/sonic.tres']
    assert b'AnimatedSprite2D' in after['res://art/sonic.tscn']
    rejected = invoke(agent, ports, action='publish_confirm', identity=identity,
                      expected_revision=1, request_id='reject', plan_id=plan['plan_id'],
                      digest=plan['digest'], approved=False)
    assert rejected['receipt']['state'] == 'REJECTED'
    assert not (tmp_path / 'project' / 'art').exists()

    plan = invoke(agent, ports, action='publish_prepare', identity=identity, expected_revision=1,
                  request_id='save-again', path='res://art/sonic.gaanimation.json')
    committed = invoke(agent, ports, action='publish_confirm', identity=identity,
                       expected_revision=1, request_id='commit', plan_id=plan['plan_id'],
                       digest=plan['digest'], approved=True)
    assert committed['receipt']['state'] == 'COMMITTED' and not committed['dirty']
    for path, raw in after.items():
        assert (tmp_path / 'project' / path[6:]).read_bytes() == raw


def test_animation_rollback_preserves_foreign_bytes(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    committed = invoke(agent, ports, action='publish_confirm', identity=identity,
                       expected_revision=1, request_id='commit', plan_id=plan['plan_id'],
                       digest=plan['digest'], approved=True)
    assert committed['receipt']['state'] == 'COMMITTED'
    target = tmp_path / 'project' / 'art' / 'sonic.png'
    target.write_bytes(b'foreign animation edit')
    with ports['animation_manual'].grant():
        answer = agent.call('graphics_animation', dict(action='publish_rollback', identity=identity,
            expected_revision=1, request_id='rollback', plan_id=plan['plan_id'], digest=plan['digest']))
    assert not answer['ok'] and answer['kind'] == 'conflict'
    assert target.read_bytes() == b'foreign animation edit'


def test_animation_rollback_after_working_edit_is_exact_and_repeat_has_no_effect(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    commit = dict(action='publish_confirm', identity=identity, expected_revision=1,
                  request_id='commit', plan_id=plan['plan_id'], digest=plan['digest'], approved=True)
    first = invoke(agent, ports, **commit)
    assert invoke(agent, ports, **commit)['receipt'] == first['receipt']
    edited = invoke(agent, ports, action='batch', identity=identity, expected_revision=1,
                    request_id='later', operations=[dict(op='frame_set', frame='frame_1',
                                                       changes=dict(duration_ms=240))])
    assert edited['revision'] == 2
    before = ports['animation_store'].load(identity['document_id'])['session']
    rollback = dict(action='publish_rollback', identity=identity, expected_revision=2,
                    request_id='rollback', plan_id=plan['plan_id'], digest=plan['digest'])
    receipt = invoke(agent, ports, **rollback)
    assert receipt['receipt']['state'] == 'ROLLED_BACK' and receipt['dirty']
    with ports['animation_manual'].grant():
        repeated = agent.call('graphics_animation', rollback)
    assert not repeated['ok'] and repeated['kind'] == 'conflict'
    assert repeated['details']['reason'] == 'already_rolled_back'
    assert ports['animation_store'].load(identity['document_id'])['session'] == before
    for item in plan['files']:
        assert not (tmp_path / 'project' / item['path'][6:]).exists()


def test_animation_stale_publication_never_writes(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    invoke(agent, ports, action='batch', identity=identity, expected_revision=1, request_id='later',
           operations=[dict(op='frame_set', frame='frame_1', changes=dict(name='Later'))])
    with ports['animation_manual'].grant():
        answer = agent.call('graphics_animation', dict(action='publish_confirm', identity=identity,
            expected_revision=2, request_id='commit', plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert not answer['ok'] and answer['kind'] == 'stale_plan'
    assert not (tmp_path / 'project' / 'art').exists()
