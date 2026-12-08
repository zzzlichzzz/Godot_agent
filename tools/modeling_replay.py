"""Hand-authored geometry oracles for the real internal modeling core port.

This is a domain reference lane, not evidence of panel/provider/Godot acceptance.
There is deliberately no public executor or test-only tool registered at runtime.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from python.kernel.errors import AppError
from python.runtime.bootstrap import build_agent, default_ports


def replay(folder, compare):
    records = json.loads((Path(folder)/'cases.json').read_text(encoding='utf-8'))
    if not isinstance(records, list) or not records:
        raise ValueError('modeling corpus must contain actual cases')
    ids = [row['id'] for row in records]
    if len(set(ids)) != len(ids):
        raise ValueError('modeling corpus IDs must be unique')
    failures, passed = [], 0
    with TemporaryDirectory(prefix='godot_agent_modeling_corpus_') as temp:
        root = Path(temp)/'project'
        root.mkdir()
        (root/'project.godot').write_text('config_version=5\n', encoding='utf-8')
        ports = default_ports(str(root), 'test', state_dir=str(Path(temp)/'state'))
        agent = build_agent(project_root=str(root), profile='test', ports=ports)
        if 'modeling.editor' in agent.disabled():
            raise ValueError('modeling.editor failed real module activation')
        core = ports['modeling_core']
        for row in records:
            try:
                doc = core.new('m')
                if row['operations']:
                    doc, _ = core.apply(doc, row['operations'], row['id'])
                # Compare the entire declared outputs, not implementation-generated goldens.
                restored = core.parse(core.serialize(doc))
                if core.serialize(restored) != core.serialize(doc):
                    raise ValueError('non-deterministic modeling serialization')
                actual = dict(ok=True, result=dict(summary=core.read(doc), diagnostics=core.diagnose(doc)))
            except AppError as error:
                actual = dict(ok=False, kind=error.kind)
            problem = compare(actual, row['expect'], '')
            if problem:
                failures.append(row['id']+': '+problem)
            else:
                passed += 1
    return len(records), passed, failures


def replay_workspace(folder, compare):
    records=json.loads((Path(folder)/'cases.json').read_text(encoding='utf-8'))
    if not isinstance(records,list) or not records:
        raise ValueError('workspace corpus is empty')
    failures=[]
    for row in records:
        with TemporaryDirectory(prefix='godot_agent_workspace_corpus_') as temp:
            root=Path(temp)/'project'
            root.mkdir()
            (root/'project.godot').write_text('config_version=5\n',encoding='utf-8')
            before=(root/'project.godot').read_bytes()
            ports=default_ports(str(root),'test',state_dir=str(Path(temp)/'state'))
            agent=build_agent(str(root),'test',ports=ports)
            def invoke(args):
                with ports['modeling_manual'].grant():
                    answer=agent.call('modeling_workspace',args)
                if not answer['ok']:
                    raise ValueError(answer)
                return answer['result']
            result=invoke(dict(action='new',request_id=row['id'],chat_id='manual',name='Chest'))
            for index,step in enumerate(row['steps']):
                result=invoke(dict(step,identity=result['identity'],request_id='step_'+str(index),
                                   expected_revision=result['summary']['revision']))
            fresh=default_ports(str(root),'test',state_dir=str(Path(temp)/'state'))
            restarted=build_agent(str(root),'test',ports=fresh)
            # Observe through independently reconstructed storage/core adapters.
            snapshot=fresh['modeling_store'].load(result['identity']['model_id'])
            session_core=fresh['modeling_sessions'].compose(fresh['modeling_core'])
            restored=session_core.restore(snapshot['session'])
            actual=dict(name=restored.document['name'],revision=restored.document['revision'],
                        dirty=snapshot['dirty'],can_undo=bool(snapshot['session']['undo']),
                        can_redo=bool(snapshot['session']['redo']),
                        outside_scope=restarted.call('modeling_workspace',dict(action='list'))['kind'],
                        project_unchanged=before==(root/'project.godot').read_bytes() and
                                          sorted(p.name for p in root.iterdir())==['project.godot'])
            difference=compare(actual,row['expect'],'')
            if difference:
                failures.append(row['id']+': '+difference)
    return len(records),len(records)-len(failures),failures
