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
