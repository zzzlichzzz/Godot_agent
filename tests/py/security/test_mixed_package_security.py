"""A mixed proposal never authorizes its tail, branches, or another chat/policy."""
import json

import pytest

from python.runtime.bootstrap import build_agent
from tests.py.transfer_t1.test_write import client, ok, physical


def action():
    return dict(action='plan',steps=[dict(action='create_file',path='res://batch.txt',content='first'),
        dict(action='edit_project_settings',operations=[dict(op='add_input_action',name='batch_one')]),
        dict(action='edit_project_settings',operations=[dict(op='add_input_action',name='batch_two')])])


def plan(client,value=None):
    return ok(client[0],'assistant_plan',dict(action=value or action()))


def confirm(client,preview,approved=True):
    return ok(client[0],'assistant_confirm',dict(plan_id=preview['plan_id'],digest=preview['digest'],approved=approved))


def advance(agent,receipt,**fields):
    return agent.call('assistant_turn',dict(text='Do not send this to a model',after=dict(
        plan_id=receipt['plan_id'],entry_id=receipt['entry_id'],**fields)))


@pytest.mark.parametrize('tail',[
    dict(action='read_file',path='res://hero.gd'),
    dict(action='plan',steps=[]),
    dict(action='create_file',path='res://project.godot',content='unapproved raw settings'),
    dict(action='create_file',path='res://addons/evil.gd',content='data'),
    dict(action='create_file',path='res://../outside.txt',content='data'),
    dict(action='create_file',path='res://batch.txt:secret',content='data'),
    dict(action='transaction',operations=[dict(action='edit_scene',scene='res://level.tscn',operations=[])]),
    dict(action='edit_scene',scene='res://level.tscn',operations=[dict(op='unavailable_operation')]),
    dict(action='edit_resource',resource='res://safe.tres',operations=[dict(op='set_property',target=[],property='p',
        value=dict(type='ResourcePath',value='res://addons/private.tres'))]),
    dict(action='edit_scene',scene='res://level.tscn',operations=[dict(op='set_node_property',node='.',property='p',
        value=dict(type='NewSubResource',value={}))]),
])
def test_forbidden_tail_is_refused_before_first_preview(client,tail):
    before=physical(client[1]);value=action();value['steps'].append(tail)
    response=client[0].call('assistant_plan',dict(action=value))
    assert not response['ok'] and physical(client[1])==before,response
    assert not list(client[2].rglob('plan_*.jsonl'))


def test_policy_change_wrong_receipt_and_no_consent_do_not_advance(client):
    agent,project,state=client;preview=plan(client);before=physical(project)
    assert not agent.call('write_apply',dict(plan_id=preview['plan_id'],digest=preview['digest']))['ok']
    assert not advance(agent,dict(plan_id=preview['plan_id'],entry_id=preview['plan_id']+'#1'))['ok']
    assert physical(project)==before
    receipt=confirm(client,preview);snapshot=physical(project)
    foreign=build_agent(profile='cli',project_root=project,state_dir=state,allow_addons=True)
    assert not advance(foreign,receipt)['ok'] and physical(project)==snapshot
    assert not advance(agent,dict(receipt,entry_id=preview['plan_id']+'#99'))['ok']
    assert advance(agent,receipt)['result']['state']=='pending_confirmation'
    assert physical(project)==snapshot


def test_previous_stage_replay_does_not_close_the_live_tail(client):
    first=confirm(client,plan(client))
    second=advance(client[0],first)['result']['plan'];receipt=confirm(client,second)
    replay=advance(client[0],first);assert not replay['ok'],replay
    following=advance(client[0],receipt)
    assert following['ok'] and following['result']['plan']['batch']['index']==3,following


def test_foreign_edit_before_next_confirm_stops_tail_without_effect(client):
    first=confirm(client,plan(client));second=advance(client[0],first)['result']['plan']
    (client[1]/'batch.txt').write_bytes(b'foreign edit');before=physical(client[1])
    response=client[0].call('assistant_confirm',dict(plan_id=second['plan_id'],digest=second['digest'],approved=True))
    assert not response['ok'] and response['kind']=='stale_plan' and physical(client[1])==before,response
    assert not advance(client[0],first)['ok']


def test_semantic_failure_stops_tail_preserving_committed_script(client):
    value=action();value['steps'][1]=dict(action='edit_scene',scene='res://missing.tscn',operations=[
        dict(op='add_node',parent='.',name='Child',type='Node')])
    receipt=confirm(client,plan(client,value));before=physical(client[1])
    response=advance(client[0],receipt)
    assert not response['ok'] and physical(client[1])==before,response
    assert not advance(client[0],receipt)['ok']


@pytest.mark.parametrize('field',['composition','expiry'])
def test_journal_composition_and_expiry_are_checked(client,field):
    preview=plan(client);receipt=confirm(client,preview);before=physical(client[1])
    path=next(client[2].rglob(preview['plan_id']+'.jsonl'))
    rows=[json.loads(line) for line in path.read_text('utf-8').splitlines()]
    if field=='composition':rows[0]['detail']['package']['stages'][-1]['operations'][0]['name']='tampered_tail'
    else:rows[0]['detail']['created_at']=0
    path.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    response=advance(client[0],receipt)
    assert not response['ok'] and physical(client[1])==before,response


def test_stop_after_commit_closes_unprepared_tail(client):
    receipt=confirm(client,plan(client));before=physical(client[1])
    assert advance(client[0],receipt,stop=True)['result']['state']=='final'
    assert not advance(client[0],receipt)['ok'] and physical(client[1])==before


def test_stop_also_invalidates_an_already_prepared_successor(client):
    receipt=confirm(client,plan(client));second=advance(client[0],receipt)['result']['plan']
    before=physical(client[1])
    assert advance(client[0],receipt,stop=True)['result']['state']=='final'
    response=client[0].call('assistant_confirm',dict(plan_id=second['plan_id'],digest=second['digest'],approved=True))
    assert not response['ok'] and response['kind']=='conflict' and physical(client[1])==before,response


@pytest.mark.parametrize('tool',['assistant_rollback','write_rollback'])
@pytest.mark.parametrize('stage',['first','middle'])
def test_rollback_closes_pending_tail_even_if_original_poststate_is_restored(client,tool,stage):
    receipt=confirm(client,plan(client))
    if stage=='middle':receipt=confirm(client,advance(client[0],receipt)['result']['plan'])
    successor=advance(client[0],receipt)['result']['plan']
    before=physical(client[1])
    path=client[1]/('batch.txt' if stage=='first' else 'project.godot')
    raw=path.read_bytes()
    args=dict(entry_id=receipt['entry_id'])
    if tool=='assistant_rollback':args['plan_id']=receipt['plan_id']
    ok(client[0],tool,args)
    path.write_bytes(raw)
    assert physical(client[1])==before
    response=client[0].call('assistant_confirm',dict(plan_id=successor['plan_id'],digest=successor['digest'],approved=True))
    assert not response['ok'] and response['kind']=='conflict' and physical(client[1])==before,response
    assert not advance(client[0],receipt)['ok']


@pytest.mark.parametrize('tool',['assistant_rollback','write_rollback'])
def test_forged_rollback_does_not_cancel_the_live_tail(client,tool):
    receipt=confirm(client,plan(client));successor=advance(client[0],receipt)['result']['plan']
    before=physical(client[1]);args=dict(entry_id=receipt['plan_id']+'#99')
    if tool=='assistant_rollback':args['plan_id']=receipt['plan_id']
    refused=client[0].call(tool,args)
    assert not refused['ok'] and physical(client[1])==before,refused
    assert confirm(client,successor)['state']=='COMMITTED'


def test_legacy_text_plan_stays_atomic_and_has_no_package_tail(client):
    value=dict(action='plan',steps=[dict(action='create_file',path='res://one.txt',content='1'),
                                  dict(action='create_file',path='res://two.txt',content='2')])
    preview=plan(client,value);assert 'batch' not in preview and len(preview['diffs'])==2
    receipt=confirm(client,preview)
    assert not advance(client[0],receipt)['ok']


def test_pending_successor_survives_agent_restart_without_new_preview(client):
    receipt=confirm(client,plan(client));first=advance(client[0],receipt)['result']['plan']
    restarted=build_agent(profile='cli',project_root=client[1],state_dir=client[2])
    repeated=advance(restarted,receipt)
    assert repeated['ok'] and repeated['result']['plan']['digest']==first['digest'],repeated
    assert repeated['result']['plan']['plan_id']==first['plan_id']


def test_noop_stage_replay_reuses_the_same_later_preview(client):
    existing=dict(action='edit_project_settings',operations=[dict(op='add_input_action',name='batch_already')])
    confirm(client,plan(client,existing))
    value=action();value['steps'].insert(1,existing)
    receipt=confirm(client,plan(client,value))
    first=advance(client[0],receipt);assert first['ok'],first
    assert first['result']['plan']['batch']['index']==3
    again=advance(client[0],receipt);assert again['ok'],again
    assert first['result']['plan']['plan_id']==again['result']['plan']['plan_id']
    path=next(client[2].rglob(first['result']['plan']['plan_id']+'.jsonl'))
    assert sum(json.loads(line)['state']=='PREPARED' for line in path.read_text('utf-8').splitlines())==1
