"""Published byte budgets fit bounded stdio; inert requests never author geometry."""
from io import BytesIO, StringIO
import json

import pytest

from python.channels.mcp.stdio import MAX_LINE, finite_json, serve_stdio
from python.modules.modeling.skill.service import build_skill

JSON_NODE_BUDGET=650_000


def compact(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')


def policy():
    text=build_skill(None).load(['mcp'])['text']
    return json.loads(next(line.removeprefix('Batch limits JSON: ')
        for line in text.splitlines() if line.startswith('Batch limits JSON: ')))


def arguments(operations,index=0):
    return dict(command='draft_batch',identity=dict(project_id='fixture',chat_id='fixture',
        session_id='fixture',model_id='fixture'),draft_id='fixture',request_id=f'chunk{index}',
        expected_revision=index,operations=operations)


def wire(args,identifier='inert-fixture'):
    return compact(dict(jsonrpc='2.0',id=identifier,method='tools/call',
        params=dict(name='modeling_ai',arguments=args)))+b'\n'


class Recorder:
    def __init__(self): self.calls=[]
    def call(self,name,args):
        self.calls.append((name,args))
        return dict(ok=True,result=dict(revision=len(self.calls)))


def planned_chunks(operations,budget):
    """Independent greedy feasibility check of the documented complete-operation rule."""
    chunks=[];current=[]
    for operation in operations:
        if len(compact(arguments([operation])))>budget['target_arguments_bytes']:
            raise ValueError('single operation exceeds target; no partial operation dispatch')
        candidate=current+[operation]
        if (len(candidate)>budget['max_operations'] or
            len(compact(arguments(candidate,len(chunks))))>budget['target_arguments_bytes']):
            chunks.append(current);current=[operation]
        else: current=candidate
    if current:chunks.append(current)
    return chunks


@pytest.mark.parametrize(('operations','minimum_chunks'), [
    ([dict(op='fixture_only',id=f'part{i}',payload='x'*175000) for i in range(66)],2),
    ([dict(op='fixture_only',id=f'part{i}',payload='🙂'*40000) for i in range(10)],1),
    ([dict(op='fixture_only',id=f'part{i}') for i in range(300)],2),
])
def test_complete_ordered_chunks_fit_real_transport_with_unicode_and_operation_limits(operations,minimum_chunks):
    budget=policy()
    assert budget==dict(max_line_bytes=MAX_LINE,target_arguments_bytes=7500000,
                        max_json_nodes=JSON_NODE_BUDGET,max_operations=256)
    chunks=planned_chunks(operations,budget)
    assert len(chunks)>=minimum_chunks and [op for chunk in chunks for op in chunk]==operations
    frames=[wire(arguments(chunk,i),str(i)) for i,chunk in enumerate(chunks)]
    assert all(len(chunk)<=256 for chunk in chunks)
    assert all(len(frame)<=MAX_LINE for frame in frames)
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(b''.join(frames)),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert [reply['id'] for reply in replies]==list(map(str,range(len(chunks))))
    assert all('error' not in reply for reply in replies)
    assert [op for _,args in recorder.calls for op in args['operations']]==operations
    assert [args['request_id'] for _,args in recorder.calls]==[f'chunk{i}' for i in range(len(chunks))]


def test_single_oversized_operation_is_not_truncated_split_or_dispatched():
    operation=dict(op='fixture_only',payload='x'*(policy()['target_arguments_bytes']+1))
    before=compact(operation)
    with pytest.raises(ValueError,match='single operation'):
        planned_chunks([operation],policy())
    assert compact(operation)==before


@pytest.mark.parametrize('frame_size',[7926133,1057958])
def test_character_failure_sized_frames_fit_new_transport_and_following_ping_survives(frame_size):
    args=arguments([dict(op='fixture_only',payload='')])
    args['operations'][0]['payload']='x'*(frame_size-len(wire(args)))
    frame=wire(args)
    assert len(frame)==frame_size and frame_size<=MAX_LINE
    assert finite_json(frame)['params']['arguments']==args
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(frame+b'{"jsonrpc":"2.0","id":"next","method":"ping"}\n'),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert len(recorder.calls)==1 and recorder.calls[0][1]==args
    assert replies[0]['id']=='inert-fixture' and 'error' not in replies[0]
    assert replies[-1]==dict(jsonrpc='2.0',id='next',result={})


def test_stdio_accepts_exact_frame_limit_and_refuses_the_next_byte():
    prefix=b'{"jsonrpc":"2.0","id":"boundary","method":"ping","padding":"'
    suffix=b'"}\n'
    exact=prefix+b'x'*(MAX_LINE-len(prefix)-len(suffix))+suffix
    oversized=prefix+b'x'*(MAX_LINE+1-len(prefix)-len(suffix))+suffix
    assert len(exact)==MAX_LINE and len(oversized)==MAX_LINE+1
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(exact+b'{"jsonrpc":"2.0","id":"next","method":"ping"}\n'),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert [reply.get('id') for reply in replies]==['boundary','next']
    assert all('error' not in reply for reply in replies) and not recorder.calls
    output=StringIO()
    serve_stdio(recorder,BytesIO(oversized+b'{"jsonrpc":"2.0","id":"next","method":"ping"}\n'),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert replies[0]==dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Request exceeds limit'))
    assert replies[-1]==dict(jsonrpc='2.0',id='next',result={})


def test_json_node_budget_rejects_before_materialization_and_recovers(monkeypatch):
    raw=b'['+(b'[],'*JSON_NODE_BUDGET)+b'0]'
    assert len(raw)<8_388_608
    def forbidden_loads(*args,**kwargs):raise AssertionError('materialized before bounded preflight')
    with monkeypatch.context() as scoped:
        scoped.setattr('python.channels.mcp.stdio.json.loads',forbidden_loads)
        with pytest.raises(ValueError,match='JSON limits'):
            finite_json(raw)
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(raw+b'\n{"jsonrpc":"2.0","id":"next","method":"ping"}\n'),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert replies[0]==dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Invalid JSON-RPC request'))
    assert replies[-1]==dict(jsonrpc='2.0',id='next',result={}) and not recorder.calls


def test_json_node_budget_accepts_exact_boundary(monkeypatch):
    raw=b'['+(b'0,'*(JSON_NODE_BUDGET-2))+b'0]'
    with monkeypatch.context() as scoped:
        scoped.setattr('python.channels.mcp.stdio.json.loads',lambda *args,**kwargs:1)
        assert finite_json(raw)==1


def test_json_depth_boundary_is_kept_and_excess_or_underflow_fails_before_load(monkeypatch):
    exact=b'['*64+b'0'+b']'*64
    value=finite_json(exact)
    for _ in range(64):value=value[0]
    assert value==0
    def forbidden_loads(*args,**kwargs):raise AssertionError('materialized before bounded preflight')
    excessive=b'['*65+b'0'+b']'*65
    underflow=b']'+b'['*65+b'0'+b']'*65
    with monkeypatch.context() as scoped:
        scoped.setattr('python.channels.mcp.stdio.json.loads',forbidden_loads)
        for raw in (excessive,underflow):
            with pytest.raises(ValueError,match='JSON limits'):
                finite_json(raw)


@pytest.mark.parametrize('raw',[b'{"nested":[1e999]}',b'[{"nested":-1e999}]'])
def test_json_walk_still_rejects_nonfinite_exponents(raw):
    with pytest.raises(ValueError,match='JSON limits'):
        finite_json(raw)


def mesh_request(triangles=10000):
    vertices=[];faces=[]
    for index in range(triangles):
        ids=[f'v{index}_{corner}' for corner in range(3)]
        positions=((index*2.,0.,0.),(index*2.+1.,0.,0.),(index*2.,1.,0.))
        vertices.extend({'id':identifier,'position':list(position)}
                        for identifier,position in zip(ids,positions))
        corners=[{'id':f'c{index}_{corner}','vertex':ids[corner],
                  'uv':[float(corner==1),float(corner==2)]} for corner in range(3)]
        faces.append({'id':f'f{index}','material':'mat','uv_island':'island','corners':corners})
    geometry={'vertices':vertices,'faces':faces,
              'uv_islands':[{'id':'island','faces':[face['id'] for face in faces]}]}
    args=arguments([dict(op='add',id='detail',type='mesh',geometry=geometry)])
    return args,wire(args,'mesh-request')


def test_representative_high_detail_complete_mesh_frame_fits_parser_budget_without_geometry_dispatch():
    args,frame=mesh_request()
    budget=policy()
    assert len(compact(args))<=budget['target_arguments_bytes']
    assert len(frame)<=budget['max_line_bytes'] and len(frame)<=MAX_LINE
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(frame),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert len(recorder.calls)==1 and recorder.calls[0]==('modeling_ai',args)
    result=json.loads(replies[0]['result']['content'][0]['text'])
    assert replies[0]['id']=='mesh-request' and result['ok'] is True
