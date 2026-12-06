"""Independent output batching fixtures; no import of another owner's internals."""
import json
from pathlib import Path
import pytest
from python.kernel.errors import AppError
from ..domain import selection, _surface
from ..api import ModelCompiler


def test_concatenation_reindexes_without_welding_or_attribute_loss():
    row = dict(vertices=[[0,0,0],[1,0,0],[0,1,0]], normals=[[0,0,1]]*3,
               uvs=[[0,0],[2,0],[0,3]], indices=[0,2,1])
    result = _surface('wood',[row,row])
    assert result['indices']==[0,2,1,3,5,4]
    assert result['vertices']==row['vertices']*2 and result['uvs']==row['uvs']*2
    result['vertices'][0][0]=100
    assert row['vertices'][0][0]==0


def test_nonfinite_or_unserializable_local_vertices_fail_before_output():
    for value in (float('inf'),float('nan'),1000001):
        with pytest.raises(AppError):
            _surface('wood',[dict(vertices=[[value,0,0]],normals=[[0,0,1]],uvs=[[0,0]],indices=[0])])


@pytest.mark.parametrize('case',json.loads((Path(__file__).resolve().parents[5]/
    'fixtures/corpus/modeling/compiler/cases.json').read_text('utf-8')))
def test_selection_corpus(case):
    doc = dict(materials=[dict(id='wood',color=[1,1,1,1]),dict(id='glass',color=[1,1,1,.5])],
        elements=[dict(id='body',type='group',parent=None),dict(id='lid',type='group',parent='body'),
          dict(id='a',parent='body',type='box',visible=True,material='wood'),
          dict(id='b',parent='body',type='cylinder',visible=True,material='wood'),
          dict(id='hidden',parent='body',type='box',visible=False,material='wood'),
          dict(id='transparent',parent='body',type='box',visible=True,material='glass')])
    if 'error' in case:
        with pytest.raises(AppError): selection(doc,case['groups'])
    else:
        result=selection(doc,case['groups'])
        assert {key:[row['id'] for row in rows] for key,rows in result.items()}==case['expected']
