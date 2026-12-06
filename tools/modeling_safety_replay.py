"""Independent numerical safety fixtures through assembled public ports only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from python.runtime.bootstrap import build_agent, default_ports


def replay(folder, compare):
    records = json.loads((Path(folder)/'cases.json').read_text('utf-8'))
    if not isinstance(records, list) or not records or any(not isinstance(row, dict) for row in records):
        raise ValueError('safety corpus must contain actual object cases')
    failures = []
    temporary = Path(gettempdir())/'opencode'
    temporary.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='modeling_safety_corpus_', dir=temporary) as temp:
        root = Path(temp)/'project'
        root.mkdir()
        (root/'project.godot').write_text('config_version=5\n', encoding='utf-8')
        ports = default_ports(str(root), 'test', state_dir=str(Path(temp)/'state'))
        agent = build_agent(str(root), 'test', ports=ports)
        if {'modeling.editor', 'modeling.safety'}.intersection(agent.disabled()):
            raise ValueError('real modeling safety activation failed')
        core, safety = ports['modeling_core'], ports['modeling_safety']
        for row in records:
            doc = core.apply(core.new('corpus_safety'), row['operations'], 'corpus_fixture')[0]
            before = core.serialize(doc)
            report = safety.qualify(core, doc, motions=row.get('motions'))
            expected = dict(qualification=row['qualification'], document_valid=row['document_valid'],
                            coverage_complete=row['coverage_complete'], renderer_evidence='not_attested')
            actual = dict(qualification=report['qualification'], document_valid=report['document_valid'],
                          coverage_complete=report['coverage']['complete'], renderer_evidence=report['renderer_evidence'])
            for key, field in (('reason', 'reasons'), ('finding', 'findings')):
                if key in row:
                    expected[key+'_present'] = True
                    actual[key+'_present'] = row[key] in {r['code'] for r in report[field]}
            if 'coverage_method' in row:
                expected['coverage_method'] = row['coverage_method']
                actual['coverage_method'] = report['coverage']['method']
            problem = compare(dict(ok=True, result=expected), dict(ok=True, result=actual), '')
            if problem:
                failures.append(str(row['id'])+': '+problem)
            if core.serialize(doc) != before:
                raise ValueError('safety qualification changed editable source')
    return len(records), len(records)-len(failures), failures
