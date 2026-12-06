"""One model proposal, multiple separately approved stages through real Godot."""
import pytest

from tests.py.panel_tf.test_model_command_feedback import conversation
from tests.py.panel_tf.test_scripted_scene_workflow import GAME, PLAYER, scene, main_scene
from tests.py.panel_tf.test_task_progression import advance, create
from tests.py.panel_tf.tf6_fixture import cold_tf6
from tests.py.transfer_t1.test_write import client, physical


def package():
    return dict(action='plan', description='Два скрипта, две сцены, главная сцена.', steps=[
        create('game.gd', GAME), create('player.gd', PLAYER), scene(),
        dict(action='create_scene', scene='res://player.tscn',
             root=dict(name='Player', type='CharacterBody2D', script='res://player.gd'), operations=[]),
        main_scene()])


def start(client, cold, monkeypatch):
    return conversation(client, cold, monkeypatch, [package(), 'Пакет пока не поддержан.'])


def test_one_response_creates_scripts_two_scenes_and_settings_with_exact_rollback(client, cold_tf6, monkeypatch, tmp_path):
    canary=tmp_path/'ORIGINAL_SCRIPT_EXECUTED'
    monkeypatch.setenv('AGENT_PREVIEW_CANARY',str(canary))
    session,post,sent=start(client,cold_tf6,monkeypatch)
    snapshots=[physical(client[1])];receipts=[]
    response=post('/chat',prompt='Создай два скрипта, две сцены и назначь главную одним пакетом.')
    targets=({'res://game.gd','res://player.gd'},{'res://game.tscn'},{'res://player.tscn'},{'res://project.godot'})
    for index,paths in enumerate(targets,1):
        assert response.status_code==200 and response.json.get('pending_confirmation'),response.json
        plan=response.json['preview']
        assert response.json['pending_action']['action']=='transaction'
        assert plan['batch']['index']==index and plan['batch']['total']==4
        assert {d['path'] for d in plan['diffs']}==paths
        assert physical(client[1])==snapshots[-1] and not canary.exists() and len(sent)==1
        confirmed=post('/chat/confirm_action',approved=True)
        assert confirmed.status_code==200 and confirmed.json['state']=='COMMITTED',confirmed.json
        receipts.append(confirmed.json);snapshots.append(physical(client[1]))
        response=advance(post,confirmed.json['continuation_request'],str(index))
    assert response.status_code==200 and response.json['state']=='final',response.json
    assert 'Пакет' in response.json['answer'] and 'запуск' in response.json['answer'].lower()
    assert session.task_text=='' and not canary.exists() and len(sent)==1
    assert 'res://game.gd' in (client[1]/'game.tscn').read_text('utf-8')
    assert 'res://player.gd' in (client[1]/'player.tscn').read_text('utf-8')
    for index,receipt in reversed(list(enumerate(receipts))):
        restored=post('/tools/call',name='assistant_rollback',args=dict(plan_id=receipt['plan_id'],entry_id=receipt['entry_id']))
        assert restored.status_code==200,restored.json
        assert physical(client[1])==snapshots[index]


@pytest.mark.parametrize('decision',['reject','stop'])
def test_rejected_middle_stage_discards_automatic_tail(client,cold_tf6,monkeypatch,decision):
    session,post,sent=start(client,cold_tf6,monkeypatch)
    assert post('/chat',prompt='Смешанный пакет').json.get('pending_confirmation')
    first=post('/chat/confirm_action',approved=True).json
    response=advance(post,first['continuation_request'])
    assert response.json.get('pending_confirmation'),response.json
    before=physical(client[1])
    response=(post('/chat/confirm_action',approved=False) if decision=='reject' else post('/chat/plan/stop'))
    assert response.status_code==200 and session.task_text=='' and session.pending is None,response.json
    assert physical(client[1])==before and not (client[1]/'game.tscn').exists() and len(sent)==1
    assert advance(post,first['continuation_request'],'2').status_code==409


def test_changed_committed_script_stops_before_next_preview_without_model_call(client,cold_tf6,monkeypatch):
    _,post,sent=start(client,cold_tf6,monkeypatch)
    assert post('/chat',prompt='Смешанный пакет').json.get('pending_confirmation')
    first=post('/chat/confirm_action',approved=True).json
    path=client[1]/'game.gd';path.write_bytes(path.read_bytes()+b'\n# foreign edit\n')
    before=physical(client[1]);response=advance(post,first['continuation_request'])
    assert response.status_code==409 and response.json['kind']=='stale_plan',response.json
    assert physical(client[1])==before and len(sent)==1 and not (client[1]/'game.tscn').exists()


def test_receipt_required_and_repeat_reuses_only_the_same_pending_stage(client,cold_tf6,monkeypatch):
    _,post,sent=start(client,cold_tf6,monkeypatch)
    response=post('/chat',prompt='Смешанный пакет')
    assert response.json.get('pending_confirmation'),response.json
    first_plan=response.json['preview']['plan_id'];before=physical(client[1])
    args=dict(text='ignored',after=dict(plan_id=first_plan,entry_id=first_plan+'#1'))
    denied=post('/tools/call',name='assistant_turn',args=args)
    assert denied.status_code==409 and physical(client[1])==before and len(sent)==1,denied.json
    committed=post('/chat/confirm_action',approved=True).json
    args['after']['entry_id']=committed['entry_id']
    pending=advance(post,committed['continuation_request']).json
    repeated=post('/tools/call',name='assistant_turn',args=args)
    assert repeated.status_code==200 and repeated.json['result']['plan']['plan_id']==pending['preview']['plan_id'],repeated.json
    assert len(sent)==1
    assert post('/chat/confirm_action',approved=True).json['state']=='COMMITTED'
    assert post('/tools/call',name='assistant_turn',args=args).status_code==409


def test_foreign_chat_cannot_advance_or_cancel_the_legitimate_package(client,cold_tf6,monkeypatch):
    session,post,sent=start(client,cold_tf6,monkeypatch)
    assert post('/chat',prompt='Смешанный пакет').json.get('pending_confirmation')
    receipt=post('/chat/confirm_action',approved=True).json;before=physical(client[1])
    args=dict(text='ignored',after={key:receipt[key] for key in ('plan_id','entry_id')})
    selected=session.gateway.selected_chat_id
    monkeypatch.setattr(session.gateway,'selected_chat_id',lambda:'another_chat')
    refused=post('/tools/call',name='assistant_turn',args=args)
    assert refused.status_code==403 and physical(client[1])==before and len(sent)==1,refused.json
    monkeypatch.setattr(session.gateway,'selected_chat_id',selected)
    assert advance(post,receipt['continuation_request']).json.get('pending_confirmation')


def test_known_package_continues_beyond_the_model_eight_step_limit(client,cold_tf6,monkeypatch):
    value=dict(action='plan',steps=[dict(action='edit_project_settings',operations=[
        dict(op='add_input_action',name='batch_'+str(index))]) for index in range(9)])
    session,post,sent=conversation(client,cold_tf6,monkeypatch,[value])
    response=post('/chat',prompt='Настрой девять действий одним ответом.')
    for index in range(1,10):
        assert response.json.get('pending_confirmation') and len(sent)==1,response.json
        assert response.json['preview']['batch']['index']==index
        receipt=post('/chat/confirm_action',approved=True)
        assert receipt.json['state']=='COMMITTED' and not receipt.json.get('continuation_limit'),receipt.json
        response=advance(post,receipt.json['continuation_request'],str(index))
    assert response.json['state']=='final' and len(sent)==1 and session.task_text=='',response.json


def test_mixed_multipart_is_not_requested_or_prepared(client,cold_tf6,monkeypatch):
    partial=dict(package(),continues=True)
    _,post,sent=conversation(client,cold_tf6,monkeypatch,[partial,'Нужен полный ответ.','Нужен полный ответ.'])
    before=physical(client[1])
    response=post('/chat',prompt='Смешанный пакет одним ответом.')
    assert response.status_code==200 and response.json['state']=='final',response.json
    assert len(sent)==2 and 'Продолжи план' not in sent[1]
    assert physical(client[1])==before and not list(client[2].rglob('plan_*.jsonl'))
