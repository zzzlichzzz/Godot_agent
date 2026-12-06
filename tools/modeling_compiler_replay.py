"""Hand-enumerated static selection oracles through actual activated public ports."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from python.kernel.errors import AppError
from python.runtime.bootstrap import build_agent, default_ports


def replay(folder, compare):
    records=json.loads((Path(folder)/'cases.json').read_text('utf-8'))
    if not isinstance(records,list) or not records:
        raise ValueError('compiler corpus must contain actual cases')
    failures=[]
    with TemporaryDirectory(prefix='godot_agent_compiler_corpus_') as temp:
        root=Path(temp)/'project'; root.mkdir()
        (root/'project.godot').write_text('config_version=5\n','utf-8')
        ports=default_ports(str(root),'test',state_dir=str(Path(temp)/'state'))
        agent=build_agent(str(root),'test',ports=ports)
        if {'modeling.editor','modeling.compiler'}.intersection(agent.disabled()):
            raise ValueError('real modeling/compiler activation failed')
        core,compiler=ports['modeling_core'],ports['modeling_compiler']
        doc,_=core.apply(core.new('corpus'),[
            dict(op='material_add',material=dict(id='glass',name='Glass',color=[1,1,1,.5],metallic=0,roughness=.5)),
            dict(op='add',id='body',type='group'),
            dict(op='add',id='lid',type='group',parent='body'),
            dict(op='add',id='a',type='box',parent='body'),
            dict(op='add',id='b',type='cylinder',parent='body'),
            dict(op='add',id='hidden',type='box',parent='body',visible=False),
            dict(op='add',id='transparent',type='box',parent='body',material='glass')], 'fixture')
        before=core.serialize(doc)
        for index,row in enumerate(records):
            try:
                result=compiler.compile(core,doc,row['groups'])
                actual=dict(ok=True,result={e['parent']:e['source_ids']
                    for e in result['elements'] if e['type']=='mesh'})
            except AppError as error:
                actual=dict(ok=False,kind=error.kind)
            expected=(dict(ok=False,kind='invalid_input') if 'error' in row
                      else dict(ok=True,result=row['expected']))
            problem=compare(actual,expected,'')
            if problem: failures.append('compiler_'+str(index)+': '+problem)
            if core.serialize(doc)!=before:
                raise ValueError('compiler changed editable source')
    return len(records),len(records)-len(failures),failures
