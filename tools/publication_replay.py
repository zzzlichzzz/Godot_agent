"""Independent file workflow oracles against the actual internal port/Dispatcher."""
from base64 import b64decode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.runtime.bootstrap import AGENT_DIR, build_agent, default_ports
from python.runtime.context import ModuleContext


def replay(folder, compare):
    records = json.loads((Path(folder)/'cases.json').read_text(encoding='utf-8'))
    if not isinstance(records,list) or not records or len({r['id'] for r in records})!=len(records):
        raise ValueError('publication corpus must contain unique real cases')
    failures = []
    for row in records:
        with TemporaryDirectory(prefix='godot_agent_publication_corpus_') as temp:
            root = Path(temp)/'project'
            root.mkdir()
            (root/'project.godot').write_bytes(b'config_version=5\n')
            ports = default_ports(str(root),'test',state_dir=str(Path(temp)/'state'))
            agent = build_agent(str(root),'test',ports=ports)
            if 'publication.files' in agent.disabled():
                raise ValueError('real publication.files activation failed')
            def dispatch(name,args):
                answer = agent.call(name,args)
                if not answer['ok']:
                    raise AppError(answer['kind'],answer['message'])
                return answer['result']
            ctx = ModuleContext('test',ports=ports,
                path_policy=PathPolicy(str(root),agent_dir=AGENT_DIR),call_tool=dispatch)
            service = ports['file_publication']
            outputs = {'res://published/a.txt':b'first\n','res://published/b.txt':b'second\n'}
            owner = dict(identity=dict(project_id='p',chat_id='c',session_id='s',model_id='m'))
            plan = service.prepare(ctx,outputs,owner,row['id'])
            same = plan==service.prepare(ctx,outputs,owner,row['id'])
            untouched = sorted(p.name for p in root.iterdir())==['project.godot']
            pages = [service.preview(ctx,plan['plan_id'],plan['digest'],owner,target,'after',0)
                     for target in outputs]
            previews = all(b64decode(page['bytes_b64'])==raw for page,raw in zip(pages,outputs.values()))
            result = service.confirm(ctx,plan['plan_id'],plan['digest'],owner,row['approved'])
            if row['rollback']:
                result = service.rollback(ctx,plan['plan_id'],plan['digest'],owner)
            if row['approved'] and not row['rollback']:
                if any((root/target[6:]).read_bytes()!=raw for target,raw in outputs.items()):
                    raise ValueError('published bytes differ from independent inputs')
            actual = dict(state=result['state'],paths_after=sorted(p.relative_to(root).as_posix()
                for p in root.rglob('*') if p.is_file() and p.name!='project.godot'),
                unchanged_before_confirm=untouched,preview_bytes_match=previews,prepared_retry_same=same)
            difference = compare(actual,row['expect'],'')
            if difference:
                failures.append(row['id']+': '+difference)
    return len(records),len(records)-len(failures),failures
