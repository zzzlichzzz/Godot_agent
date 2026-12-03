"""Reference lane using real registry/owners, not a fake provider acceptance test."""
import json
from pathlib import Path
from tools.corpus_temp import CorpusDirectory
from python.runtime.bootstrap import build_agent,default_ports
from python.substrate.editor.modeling_ai import ModelingAIAuthority


def replay(folder,compare):
    folder=Path(folder);rows=json.loads((folder/'cases.json').read_text(encoding='utf-8'))
    if not rows:raise ValueError('Empty modeling skill/AI corpus')
    failures=[]
    for row in rows:
        with CorpusDirectory(prefix='modeling_ai_corpus_') as tmp:
            root=Path(tmp)/'project';root.mkdir();marker=root/'project.godot'
            marker.write_bytes(b'config_version=5\n');ports=default_ports(str(root),'test',state_dir=str(Path(tmp)/'state'))
            ports['modeling_ai_authority']=ModelingAIAuthority()
            agent=build_agent(str(root),'test',ports=ports)
            def manual(**args):
                with ports['modeling_manual'].grant():answer=agent.call('modeling_workspace',args)
                if not answer['ok']:raise ValueError(answer)
                return answer['result']
            if folder.name=='skill':
                answer=agent.call('modeling_skill',{k:v for k,v in row.items() if k in ('command','sections')})
                if not answer['ok']:actual=dict(kind=answer['kind'])
                elif row['command']=='discover':
                    actual={k:answer['result'][k] for k in ('availability','skill_id','sections')}
                else:
                    loaded=answer['result']
                    actual=dict(sections=row['sections'],has_rules='## rules' in loaded['text'],has_schema='## schema' in loaded['text'])
            else:
                made=manual(action='new',request_id='new',chat_id='chat',name='Chest');identity=made['identity']
                context=manual(action='ai_context',identity=identity,expected_revision=0,ids=[],fields=['id','name','geometry'])
                scope=dict(ticket_id='corpus_approved_ticket',draft_id='proposal',context=context,recipient=dict(kind='test'))
                def ai(command,**kw):
                    with ports['modeling_ai_authority'].approve(scope),ports['modeling_ai_authority'].grant('chat'):
                        out=agent.call('modeling_ai',dict(command=command,identity=identity,draft_id='proposal',request_id=command,**kw))
                    if not out['ok']:raise ValueError(out)
                    return out['result']
                ai('draft_create',expected_revision=0)
                ai('draft_batch',expected_revision=0,operations=[dict(op='add',type='box',id='b')])
                offered=ai('draft_diagnostics' if row['decision']=='none' else 'draft_offer')
                if row['decision']=='undo':manual(action='undo',identity=identity,expected_revision=1,request_id='undo')
                working=manual(action='state',identity=identity)['summary']
                direct=agent.call('modeling_ai',dict(command='draft_offer',identity=identity,draft_id='proposal',request_id='bad'))
                actual=dict(result_state=offered['state'],draft_parts=offered['summary']['parts'],working_parts=working['parts'],
                            working_revision=working['revision'],direct=direct['kind'])
            actual['project_unchanged']=marker.read_bytes()==b'config_version=5\n' and sorted(p.name for p in root.iterdir())==['project.godot']
            problem=compare(actual,row['expect'],'')
            if problem:failures.append(row['id']+': '+problem)
    return len(rows),len(rows)-len(failures),failures
