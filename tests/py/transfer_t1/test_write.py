"""Native case provenance + physical preview/confirmation/rollback security."""
import base64
import json
from pathlib import Path
import socket
import pytest
from python.runtime.bootstrap import build_agent, default_ports
from tests.py.transfer_t1.observations import GD,SCENE

ROOT=Path(__file__).resolve().parents[3]
REFERENCE=ROOT/'fixtures/corpus/assistant/write/reference.json'
DATA=json.loads(REFERENCE.read_bytes())

def physical(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}

@pytest.fixture
def client(tmp_path,monkeypatch):
    project=tmp_path/'project';project.mkdir();state=tmp_path/'state'
    for name,text in {'project.godot':'[application]\nconfig/name="T1"\n','hero.gd':GD,
                      'hero.gd.uid':'uid://t1\n','level.tscn':SCENE}.items():
        (project/name).write_bytes(text.encode())
    def denied(*_args,**_kwargs): raise AssertionError('test attempted real network')
    for name in ('getaddrinfo',): monkeypatch.setattr(socket,name,denied)
    monkeypatch.setattr(socket.socket,'connect',denied);monkeypatch.setattr(socket.socket,'connect_ex',denied)
    monkeypatch.setenv('GODOT_AGENT_CONFIG_DIR',str(tmp_path/'config'))
    agent=build_agent(profile='cli',project_root=project,state_dir=state)
    return agent,project,state

def ok(agent,tool,args):
    value=agent.call(tool,args);assert value['ok'],value
    return value['result']

@pytest.mark.parametrize('case',DATA['cases'],ids=lambda c:c['id'])
def test_native_preview_parity_no_project_write(client,case):
    agent,project,_=client;before=physical(project);expected=DATA['observations'][case['id']]
    answer=agent.call('assistant_plan',{'action':case['action']})
    assert physical(project)==before
    if 'error' in expected:
        assert not answer['ok'];assert answer['kind']=='invalid_input'
        assert expected['message'] in answer['message'];return
    assert answer['ok'],answer;preview=answer['result']
    converted=[{'path':d['path'],'before':None if d['before'] is None else base64.b64encode(d['before'].encode()).decode(),
                'after':None if d['after'] is None else base64.b64encode(d['after'].encode()).decode()} for d in preview['diffs']]
    assert converted==expected['files']
    bypass=agent.call('write_apply',{'plan_id':preview['plan_id'],'digest':preview['digest']})
    assert not bypass['ok'] and bypass['kind']=='denied'
    assert physical(project)==before
    applied=ok(agent,'assistant_confirm',{'plan_id':preview['plan_id'],'digest':preview['digest'],'approved':True})
    assert applied['state']=='COMMITTED'
    after=dict(before)
    for item in expected['files']:
        path=item['path'][6:]
        if item['after'] is None: after.pop(path)
        else: after[path]=base64.b64decode(item['after'])
    assert physical(project)==after
    rollback=ok(agent,'assistant_rollback',{'plan_id':preview['plan_id'],'entry_id':applied['entry_id']})
    assert rollback['state']=='ROLLED_BACK' and physical(project)==before

def preview(client,action=None):
    agent,project,state=client
    result=ok(agent,'assistant_plan',{'action':action or DATA['cases'][0]['action']})
    return result

def test_rejection_expires_plan_without_write(client):
    agent,project,_=client;before=physical(project);plan=preview(client)
    args=dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=False)
    assert ok(agent,'assistant_confirm',args)['state']=='REJECTED'
    assert not agent.call('assistant_confirm',dict(args,approved=True))['ok']
    assert physical(project)==before

def test_wrong_digest_no_pending_and_implicit_approval_denied(client):
    agent,project,_=client;before=physical(project);plan=preview(client)
    for args in [dict(plan_id=plan['plan_id'],digest='0'*64,approved=True),
                 dict(plan_id='missing',digest=plan['digest'],approved=True),
                 dict(plan_id=plan['plan_id'],digest=plan['digest']),
                 dict(plan_id=plan['plan_id'],digest=plan['digest'],approved='yes')]:
        assert not agent.call('assistant_confirm',args)['ok']
    assert physical(project)==before

def test_policy_change_or_other_project_denied(client,tmp_path):
    agent,project,state=client;plan=preview(client);before=physical(project)
    for changed in [build_agent(profile='cli',project_root=project,state_dir=state,allow_addons=True),
                    build_agent(profile='cli',project_root=tmp_path/'other',state_dir=state)]:
        answer=changed.call('assistant_confirm',dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
        assert not answer['ok'] and answer['kind']=='denied'
    assert physical(project)==before

def test_stale_file_preflight_no_partial_write(client):
    agent,project,_=client;plan=preview(client,DATA['cases'][8]['action'])
    (project/'hero.gd').write_bytes(b'extends Node\n# foreign edit\n');before=physical(project)
    answer=agent.call('assistant_confirm',dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
    assert not answer['ok'] and physical(project)==before

def test_foreign_edit_blocks_rollback_and_confirmation_replay(client):
    agent,project,_=client;plan=preview(client)
    args=dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    receipt=ok(agent,'assistant_confirm',args)
    assert not agent.call('assistant_confirm',args)['ok']
    (project/'new.gd').write_bytes(b'extends Node\n# foreign edit\n');before=physical(project)
    assert not agent.call('assistant_rollback',dict(plan_id=plan['plan_id'],entry_id=receipt['entry_id']))['ok']
    assert physical(project)==before

def test_ttl_is_from_preview_not_journal_mtime(client):
    agent,project,state=client;plan=preview(client);before=physical(project)
    # Locate the real journal physically; do not alter a project file.
    path=next(state.rglob(plan['plan_id']+'.jsonl'))
    # WAL rows contain UTF-8 project/policy paths, regardless of the system locale.
    rows=[json.loads(s) for s in path.read_text(encoding='utf-8').splitlines()]
    rows[0]['detail']['created_at']=0
    path.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    answer=agent.call('assistant_confirm',dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
    assert not answer['ok'] and answer['kind']=='not_found' and physical(project)==before

def test_effect_failure_compensates_all_previous_steps(client,monkeypatch):
    agent,project,state=client
    ports=default_ports(project,'cli',state_dir=state)
    writer=ports['writer'];count=[0]
    for method in ('write_raw','create'):
        original=getattr(writer,method)
        def broken(*args,_original=original,**kwargs):
            count[0]+=1
            if count[0]==2: raise OSError('owned injected effect failure')
            return _original(*args,**kwargs)
        monkeypatch.setattr(writer,method,broken)
    agent=build_agent(profile='cli',project_root=project,state_dir=state,ports=ports)
    before=physical(project);plan=ok(agent,'assistant_plan',{'action':DATA['cases'][8]['action']})
    answer=agent.call('assistant_confirm',dict(plan_id=plan['plan_id'],digest=plan['digest'],approved=True))
    assert not answer['ok'] and count[0]>=2 and physical(project)==before

@pytest.mark.parametrize(('original', 'search', 'replacement', 'expected'), [
    (
        b'\xef\xbb\xbfusing Godot;\r\nclass Player : Node {\r\n\tvoid Step() {}\r\n}\r\n',
        'void Step()', 'void Advance()',
        b'\xef\xbb\xbfusing Godot;\r\nclass Player : Node {\r\n\tvoid Advance() {}\r\n}\r\n',
    ),
    (
        b'class Player : Node {\n\tvoid Step() {}\n}\n',
        'void Step() {}', 'void Advance() {\n\treturn;\n}',
        b'class Player : Node {\n\tvoid Advance() {\n\treturn;\n}\n}\n',
    ),
    (
        b'\xef\xbb\xbfclass Player : Node {\r\n\tvoid Step() {}\n}\r\n',
        'void Step() {}', 'void Advance() {\n\treturn;\n}',
        b'\xef\xbb\xbfclass Player : Node {\r\n\tvoid Advance() {\r\n\treturn;\r\n}\n}\r\n',
    ),
    (
        b'class Player : Node {\r\tvoid Step() {}\r}\r',
        'void Step() {}', 'void Advance() {\n\treturn;\n}',
        b'class Player : Node {\r\tvoid Advance() {\r\treturn;\r}\r}\r',
    ),
    (
        b'class Player {}',
        '{}', '{\r\n\tvoid Step() {}\r\n}',
        b'class Player {\n\tvoid Step() {}\n}',
    ),
])
def test_csharp_text_transaction_preview_confirm_preserves_format_and_exact_rollback(
        client, original, search, replacement, expected):
    agent,project,_=client
    (project/'Player.cs').write_bytes(original)
    before=physical(project)
    action={'action':'transaction','operations':[{
        'action':'patch_file','path':'res://Player.cs','search':search,
        'replace':replacement}]}
    plan=ok(agent,'assistant_plan',{'action':action})
    assert plan['diffs']==[{'path':'res://Player.cs','before':original.decode(),'after':expected.decode()}]
    assert physical(project)==before
    receipt=ok(agent,'assistant_confirm',{
        'plan_id':plan['plan_id'],'digest':plan['digest'],'approved':True})
    assert (project/'Player.cs').read_bytes()==expected
    rollback=ok(agent,'assistant_rollback',{
        'plan_id':plan['plan_id'],'entry_id':receipt['entry_id']})
    assert rollback['state']=='ROLLED_BACK' and physical(project)==before

def test_csharp_text_transaction_rejects_non_utf8_without_changes(client):
    agent,project,state=client
    (project/'Player.cs').write_bytes(b'\xffclass Player {}')
    before=physical(project)
    answer=agent.call('assistant_plan',{'action':{
        'action':'transaction','operations':[{
            'action':'patch_file','path':'res://Player.cs','search':'Player',
            'replace':'Avatar'}]}})
    assert not answer['ok'] and 'UTF-8' in answer['message']
    assert physical(project)==before and not list(state.rglob('plan_*.jsonl'))

@pytest.mark.parametrize(('raw','search','count'), [
    (b'// 111\r\n', '11', 2),
    (b'// ababababa', 'aba', 4),
    (b'// x\r\nx\nx\r', 'x\nx', 2),
    (b'', '\ufeff', 0),  # Sanitizing the requested search must not turn it into an insertion.
])
def test_csharp_patch_requires_one_unambiguous_position_before_wal(client,raw,search,count):
    agent,project,state=client
    (project/'Player.cs').write_bytes(raw)
    before=physical(project)
    answer=agent.call('assistant_plan',{'action':{
        'action':'transaction','operations':[
            {'action':'create_file','path':'res://notes.txt','content':'pending'},
            {'action':'patch_file','path':'res://Player.cs','search':search,'replace':'changed'}]}})
    assert not answer['ok'] and answer['kind']=='invalid_input',answer
    assert answer['details']=={'match_count':count,'path':'res://Player.cs'}
    assert physical(project)==before and not list(state.rglob('plan_*.jsonl'))

def test_csharp_file_creation_preview_confirm_and_exact_rollback(client):
    agent,project,_=client
    before=physical(project)
    plan=ok(agent,'assistant_plan',{'action':{
        'action':'create_file','path':'res://Player.cs',
        'content':'using Godot;\r\nclass Player : Node {}\r\n'}})
    assert physical(project)==before
    receipt=ok(agent,'assistant_confirm',{
        'plan_id':plan['plan_id'],'digest':plan['digest'],'approved':True})
    assert (project/'Player.cs').read_bytes()==b'using Godot;\nclass Player : Node {}\n'
    rollback=ok(agent,'assistant_rollback',{
        'plan_id':plan['plan_id'],'entry_id':receipt['entry_id']})
    assert rollback['state']=='ROLLED_BACK' and physical(project)==before
