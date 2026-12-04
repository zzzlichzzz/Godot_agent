"""Actual graphics dispatcher and shared WAL funnel, including binary PNG bytes."""
from base64 import b64decode
import pytest
from tests.py.integration.test_modeling_workspace import assembled
from python.formats.png import decode


def invoke(agent, ports, **args):
    with ports['graphics_manual'].grant(): answer = agent.call('graphics_workspace', args)
    assert answer['ok'], answer
    return answer['result']


def prepare(tmp_path):
    agent, ports = assembled(tmp_path)
    current = invoke(agent, ports, action='new', request_id='new', chat_id='manual', name='Sprite', width=8, height=8)
    identity = current['identity']
    current = invoke(agent, ports, action='batch', identity=identity, expected_revision=0, request_id='draw',
        operations=[dict(op='paint', layer='layer_1', points=[[0, 0], [7, 7]], color=[255, 0, 0, 255], size=1)])
    plan = invoke(agent, ports, action='publish_prepare', identity=identity, expected_revision=1,
        request_id='save', path='res://art/player/player.gagraphics.json')
    return agent, ports, identity, plan


def decision(agent, ports, identity, plan, approved=True):
    return invoke(agent, ports, action='publish_confirm', identity=identity, expected_revision=1,
        request_id='decision', plan_id=plan['plan_id'], digest=plan['digest'], approved=approved)


def test_binary_bundle_preview_refusal_confirmation_reopen_and_rollback(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    assert len(plan['files']) == 4 and not (tmp_path/'project/art').exists()
    after = {}
    for item in plan['files']:
        page = invoke(agent, ports, action='publish_preview', identity=identity, plan_id=plan['plan_id'],
            digest=plan['digest'], path=item['path'], side='after', offset=0, limit=32768)
        after[item['path']] = b64decode(page['bytes_b64'])
    png = after['res://art/player/player.png']
    width, height, pixels = decode(png)
    assert (width, height) == (8, 8) and pixels[:4] == bytes([255, 0, 0, 255])
    assert list(pixels[3::4]).count(255) == 8 and list(pixels[3::4]).count(0) == 56
    assert b'texture_filter = 1' in after['res://art/player/player.tscn']
    assert b'player.png' in after['res://art/player/player.tres']
    assert decision(agent, ports, identity, plan, False)['receipt']['state'] == 'REJECTED'
    assert not (tmp_path/'project/art').exists()
    plan = invoke(agent, ports, action='publish_prepare', identity=identity, expected_revision=1,
        request_id='save-approved', path='res://art/player/player.gagraphics.json')
    result = decision(agent, ports, identity, plan)
    assert not result['dirty'] and result['receipt']['state'] == 'COMMITTED'
    for path, raw in after.items(): assert (tmp_path/'project'/path[6:]).read_bytes() == raw
    journal = ports['journal'].read(plan['plan_id'])
    assert journal[0]['state'] == 'PREPARED'
    assert len([row for row in journal if row['state'] == 'EFFECT_INTENT']) == 6
    invoke(agent, ports, action='close', identity=identity, expected_revision=1, request_id='close', discard=False)
    opened = invoke(agent, ports, action='open', request_id='open', chat_id='manual', path='res://art/player/player.gagraphics.json')
    assert opened['identity']['document_id'] == identity['document_id'] and opened['identity'] != identity
    result = invoke(agent, ports, action='publish_rollback', identity=opened['identity'], expected_revision=1,
        request_id='rollback', plan_id=plan['plan_id'], digest=plan['digest'])
    assert result['receipt']['state'] == 'ROLLED_BACK' and not (tmp_path/'project/art').exists()


def test_binary_failure_restores_exact_bytes(tmp_path, monkeypatch):
    agent, ports, identity, plan = prepare(tmp_path)
    create = ports['writer'].create
    def fail_png(path, raw):
        assert any(row['state'] == 'EFFECT_INTENT' and row.get('target') == 'res://'+path
                   for row in ports['journal'].read(plan['plan_id']))
        if path.endswith('.png'): raise OSError('injected binary write failure')
        return create(path, raw)
    monkeypatch.setattr(ports['writer'], 'create', fail_png)
    with ports['graphics_manual'].grant():
        answer = agent.call('graphics_workspace', dict(action='publish_confirm', identity=identity, expected_revision=1,
            request_id='decision', plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert not answer['ok'] and not (tmp_path/'project/art').exists()


def test_foreign_edit_blocks_binary_rollback_and_stale_document_blocks_confirmation(tmp_path):
    agent, ports, identity, plan = prepare(tmp_path)
    decision(agent, ports, identity, plan)
    path = tmp_path/'project/art/player/player.png'; path.write_bytes(b'foreign subsequent bytes\x00\xff')
    with ports['graphics_manual'].grant():
        answer = agent.call('graphics_workspace', dict(action='publish_rollback', identity=identity,
            expected_revision=1, request_id='rollback', plan_id=plan['plan_id'], digest=plan['digest']))
    assert not answer['ok'] and path.read_bytes() == b'foreign subsequent bytes\x00\xff'
    plan = invoke(agent, ports, action='publish_prepare', identity=identity, expected_revision=1,
        request_id='second-save', path='res://art/player/player.gagraphics.json')
    invoke(agent, ports, action='batch', identity=identity, expected_revision=1, request_id='newer',
        operations=[dict(op='document_set', name='Newer')])
    with ports['graphics_manual'].grant():
        answer = agent.call('graphics_workspace', dict(action='publish_confirm', identity=identity,
            expected_revision=2, request_id='stale', plan_id=plan['plan_id'], digest=plan['digest'], approved=True))
    assert answer['kind'] == 'stale_plan' and path.read_bytes() == b'foreign subsequent bytes\x00\xff'


def test_binary_create_rejects_ambiguous_or_malformed_payloads():
    from python.modules.editing.shared.script_edits import apply_step
    from python.kernel.errors import AppError
    for payload in ({'text': 'x', 'bytes_b64': 'AA=='}, {'bytes_b64': '%'}, {'bytes_b64': 4}):
        with pytest.raises(AppError): apply_step(None, dict(op='create', expected_hash='', target='res://x.png', payload=payload))


def test_png_import_is_private_and_has_no_file_write_authority(tmp_path):
    from python.formats.png import encode
    agent, ports = assembled(tmp_path)
    path = tmp_path/'project/input.png'; raw = encode(2, 1, bytes([2, 4, 6, 255, 0, 0, 0, 0])); path.write_bytes(raw)
    result = invoke(agent, ports, action='import_png', request_id='import', chat_id='manual', path='res://input.png')
    doc = invoke(agent, ports, action='read', identity=result['identity'])['document']
    assert doc['width'] == 2 and doc['height'] == 1 and result['dirty']
    assert path.read_bytes() == raw and sorted(p.name for p in (tmp_path/'project').iterdir()) == ['input.png', 'project.godot']
