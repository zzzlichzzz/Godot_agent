"""Published byte budgets fit bounded stdio; inert requests never author geometry."""
from io import BytesIO, StringIO
import json

import pytest

from python.channels.mcp.stdio import MAX_LINE, finite_json, serve_stdio
from python.modules.modeling.skill.service import build_skill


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


@pytest.mark.parametrize('operations', [
    [dict(op='fixture_only',id=f'part{i}',payload='x'*175000) for i in range(66)],
    [dict(op='fixture_only',id=f'part{i}',payload='🙂'*40000) for i in range(10)],
    [dict(op='fixture_only',id=f'part{i}') for i in range(300)],
])
def test_complete_ordered_chunks_fit_real_transport_with_unicode_and_operation_limits(operations):
    budget=policy()
    assert budget==dict(max_line_bytes=MAX_LINE,target_arguments_bytes=900000,max_operations=256)
    chunks=planned_chunks(operations,budget)
    assert len(chunks)>1 and [op for chunk in chunks for op in chunk]==operations
    frames=[wire(arguments(chunk,i),str(i)) for i,chunk in enumerate(chunks)]
    assert all(len(chunk)<=256 for chunk in chunks)
    assert all(len(frame)<MAX_LINE for frame in frames)
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(b''.join(frames)),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert [reply['id'] for reply in replies]==list(map(str,range(len(chunks))))
    assert all('error' not in reply for reply in replies)
    assert [op for _,args in recorder.calls for op in args['operations']]==operations
    assert [args['request_id'] for _,args in recorder.calls]==[f'chunk{i}' for i in range(len(chunks))]


def test_single_oversized_operation_is_not_truncated_split_or_dispatched():
    operation=dict(op='fixture_only',payload='x'*900001)
    before=compact(operation)
    with pytest.raises(ValueError,match='single operation'):
        planned_chunks([operation],policy())
    assert compact(operation)==before


@pytest.mark.parametrize('frame_size',[7926133,1057958])
def test_character_failure_sized_frames_never_dispatch_and_following_ping_survives(frame_size):
    args=arguments([dict(op='fixture_only',payload='')])
    args['operations'][0]['payload']='x'*(frame_size-len(wire(args)))
    frame=wire(args)
    assert len(frame)==frame_size and finite_json(frame)['params']['arguments']==args
    recorder,output=Recorder(),StringIO()
    serve_stdio(recorder,BytesIO(frame+b'{"jsonrpc":"2.0","id":"next","method":"ping"}\n'),output)
    replies=[json.loads(line) for line in output.getvalue().splitlines()]
    assert not recorder.calls
    assert replies[0]==dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Request exceeds limit'))
    assert replies[-1]==dict(jsonrpc='2.0',id='next',result={})
