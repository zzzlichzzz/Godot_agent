"""Real CLI translation, explicit approval, and the existing write funnel."""
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import pytest
from python.channels.cli.main import main
from .test_write import client,physical
from .test_turn import with_packets,packet

ROOT=Path(__file__).resolve().parents[3]

def invoke(client,words):
    agent,project,state=client;out=io.StringIO()
    code=main(['--project',str(project),'--state-dir',str(state),*words],
              agent_factory=lambda **kwargs:agent,stdout=out)
    return code,json.loads(out.getvalue())

def test_cli_preview_confirm_and_rollback_use_same_agent(client):
    agent,project,state=client;before=physical(project)
    action=dict(action='create_file',path='res://cli.gd',content='extends Node\n')
    code,answer=invoke(client,['plan','--action',json.dumps(action)])
    assert code==0 and physical(project)==before
    plan=answer['result'];words=[plan['plan_id'],plan['digest']]
    code,answer=invoke(client,['confirm',*words,'--approve'])
    assert code==0 and answer['result']['state']=='COMMITTED' and 'cli.gd' in physical(project)
    entry=answer['result']['entry_id']
    code,answer=invoke(client,['rollback',plan['plan_id'],entry])
    assert code==0 and answer['result']['state']=='ROLLED_BACK' and physical(project)==before

def test_cli_confirm_requires_explicit_approval_option(client):
    agent,project,state=client;before=physical(project)
    with pytest.raises(SystemExit) as caught:
        invoke(client,['confirm','missing','a'*64])
    assert caught.value.code==2 and physical(project)==before

def test_cli_malformed_action_is_data_not_a_command(client):
    _,project,_=client;before=physical(project)
    code,answer=invoke(client,['plan','--action','not json'])
    assert code==1 and answer['kind']=='invalid_input' and physical(project)==before

def test_cli_traversing_confirmation_never_opens_foreign_journal(client):
    _,project,_=client;before=physical(project)
    code,answer=invoke(client,['confirm','../foreign','a'*64,'--approve'])
    assert code==1 and answer['kind']=='invalid_input' and physical(project)==before

def test_cli_turn_can_only_prepare_not_autoapprove(client):
    agent,_,project=with_packets(client,[packet(dict(action='create_file',path='res://cli.gd',content='extends Node\n'))])
    before=physical(project)
    code,answer=invoke((agent,project,client[2]),['turn','create cli script'])
    assert code==0 and answer['result']['state']=='pending_confirmation' and physical(project)==before

def cli_process(project,state,*words):
    env=os.environ.copy();env['GODOT_AGENT_CONFIG_DIR']=str(state/'config')
    process=subprocess.run([sys.executable,'-B','-m','python.channels.cli.main',
                            '--project',str(project),'--state-dir',str(state),*words],
                           cwd=ROOT,env=env,capture_output=True,text=True,
                           encoding='utf-8-sig',errors='replace',timeout=120)
    try:
        answer=json.loads(process.stdout)
    except json.JSONDecodeError:
        raise AssertionError((process.returncode,process.stdout,process.stderr))
    return process.returncode,answer

def test_cli_subprocess_sequence_isolated_spaces_refusal_recovery_and_wrong_project(tmp_path):
    project=tmp_path/'project with spaces';foreign=tmp_path/'foreign project';state=tmp_path/'external state'
    for root,name in ((project,'CLI source'),(foreign,'Foreign source')):
        root.mkdir();(root/'project.godot').write_text(
            '[application]\nconfig/name="%s"\n'%name,encoding='utf-8')
    assert cli_process(project,state,'health')[0]==0
    before=physical(project);foreign_before=physical(foreign)
    bad_code,bad=cli_process(project,state,'plan','--action','not json')
    assert bad_code==1 and bad['kind']=='invalid_input' and physical(project)==before
    action=json.dumps({'action':'create_file','path':'res://cli-proof.txt','content':'approved bytes\n'})
    code,planned=cli_process(project,state,'plan','--action',action)
    assert code==0 and planned['ok'] and planned['result']['state']=='PREPARED'
    identity=planned['result']
    code,rejected=cli_process(project,state,'confirm',identity['plan_id'],identity['digest'],'--reject')
    assert code==0 and rejected['ok'] and rejected['result']['state']=='REJECTED'
    assert physical(project)==before
    code,planned=cli_process(project,state,'plan','--action',action)
    assert code==0 and planned['ok']
    identity=planned['result']
    code,committed=cli_process(project,state,'confirm',identity['plan_id'],identity['digest'],'--approve')
    assert code==0 and committed['ok'] and committed['result']['state']=='COMMITTED'
    assert (project/'cli-proof.txt').read_bytes()==b'approved bytes\n'
    code,rolled_back=cli_process(project,state,'rollback',identity['plan_id'],committed['result']['entry_id'])
    assert code==0 and rolled_back['ok'] and rolled_back['result']['state']=='ROLLED_BACK'
    assert physical(project)==before
    second=json.dumps({'action':'create_file','path':'res://foreign-proof.txt','content':'must stay absent\n'})
    code,planned=cli_process(project,state,'plan','--action',second)
    assert code==0 and planned['ok']
    identity=planned['result']
    code,wrong=cli_process(foreign,state,'confirm',identity['plan_id'],identity['digest'],'--approve')
    assert code==1 and not wrong['ok'] and physical(project)==before and physical(foreign)==foreign_before
    code,rejected=cli_process(project,state,'confirm',identity['plan_id'],identity['digest'],'--reject')
    assert code==0 and rejected['ok'] and rejected['result']['state']=='REJECTED'
    assert physical(project)==before and physical(foreign)==foreign_before
