"""Hand-authored pixel oracles through actual module/authority/recovery composition."""
from base64 import b64decode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from python.runtime.bootstrap import build_agent, default_ports


def replay(folder, compare):
    cases = json.loads((Path(folder)/'cases.json').read_text(encoding='utf-8'))
    if not isinstance(cases, list) or not cases or len({c['id'] for c in cases}) != len(cases):
        raise ValueError('Graphics corpus must contain unique nonempty cases')
    problems = []
    for row in cases:
        with TemporaryDirectory(prefix='godot_agent_graphics_corpus_') as temp:
            root, state = Path(temp)/'project', Path(temp)/'state'; root.mkdir()
            sentinel = b'config_version=5\n'; (root/'project.godot').write_bytes(sentinel)
            ports = default_ports(str(root), 'test', state_dir=str(state))
            agent = build_agent(str(root), 'test', ports=ports)
            def invoke(args):
                with ports['graphics_manual'].grant(): return agent.call('graphics_workspace', args)
            current = invoke(dict(action='new', request_id=row['id'], chat_id='manual', name='Pixels', width=2, height=2))['result']
            scope = dict(ticket_id='corpus_ticket',draft_id='corpus_draft',transport='panel',recipient=dict(kind='local',name='corpus'),
                context=invoke(dict(action='ai_context',identity=current['identity']))['result']) if row.get('ai') else None
            errors = []
            for index, step in enumerate(row['steps']):
                if step.get('command'):
                    with ports['graphics_ai_authority'].approve(scope), ports['graphics_ai_authority'].grant('manual'):
                        answer=agent.call('graphics_ai',dict(step,identity=current['identity'],draft_id='corpus_draft',request_id='step_'+str(index)))
                else:
                    answer = invoke(dict(step, identity=current['identity'], expected_revision=current['revision'], request_id='step_'+str(index)))
                if answer['ok']: current = invoke(dict(action='state',identity=current['identity']))['result']
                else: errors.append(answer['kind'])
            # Reconstruct the real store/runtime instead of inspecting an in-memory result.
            ports = default_ports(str(root), 'test', state_dir=str(state))
            agent = build_agent(str(root), 'test', ports=ports)
            current = invoke(dict(action='state', identity=current['identity']))['result']
            read = invoke(dict(action='read', identity=current['identity']))['result']
            actual = dict(revision=current['revision'], rgba=list(b64decode(read['composite'])),
                can_undo=current['can_undo'], can_redo=current['can_redo'], failures=errors,
                outside_scope=agent.call('graphics_workspace', dict(action='list'))['kind'],
                project_unchanged=(root/'project.godot').read_bytes() == sentinel and sorted(p.name for p in root.iterdir()) == ['project.godot'])
            difference = compare(actual, row['expect'], '')
            if difference: problems.append(row['id']+': '+difference)
    return len(cases), len(cases)-len(problems), problems
