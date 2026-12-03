"""Independent wire examples: Responses is not Chat Completions or tool authority."""
import json
import pytest

from python.substrate.llm.api import openai_compat as oc
from python.substrate.llm.api import responses_compat as transport


class Reply:
    def __init__(self,data): self.data=data; self.closed=False
    def read(self,n=-1):
        part=self.data if n<0 else self.data[:n]
        self.data=self.data[len(part):]
        return part
    read1=read
    def close(self): self.closed=True


def install(monkeypatch,data):
    calls=[]
    reply=Reply(data)
    def opened(*args,**kwargs): calls.append((args,kwargs)); return reply
    monkeypatch.setattr(oc,'_open',opened)
    return calls,reply


def test_explicit_response_payload_never_reuses_remote_state():
    body=transport.build_body('m',[dict(role='system',content='rule'),dict(role='user',content='task')],max_tokens=64)
    assert body==dict(model='m',input=[dict(role='system',content='rule'),dict(role='user',content='task')],
        stream=True,store=False,max_output_tokens=64)
    assert 'messages' not in body and 'previous_response_id' not in body and 'tools' not in body


def example(status='completed'):
    return dict(status=status,model='m',output=[dict(type='message',role='assistant',content=[
        dict(type='output_text',text='hello')])],usage=dict(input_tokens=5,output_tokens=2,total_tokens=7))


def test_complete_request_uses_exact_endpoint_and_normalized_result(monkeypatch):
    calls,reply=install(monkeypatch,json.dumps(example()).encode())
    result=transport.complete_chat('https://api.example/v1/responses','secret','m',[])
    assert calls[0][0][0]=='https://api.example/v1/responses'
    assert calls[0][0][4]['store'] is False and not calls[0][0][4]['stream']
    assert result['text']=='hello' and result['finish_reason']=='stop'
    assert result['usage']==dict(prompt_tokens=5,completion_tokens=2,total_tokens=7)
    assert reply.closed


def sse(*events):
    return ''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n' for e in events).encode()


def test_sse_deltas_reasoning_terminal_and_usage(monkeypatch):
    calls,reply=install(monkeypatch,sse(
        dict(type='response.reasoning_summary_text.delta',delta='think'),
        dict(type='response.output_text.delta',delta='hel'),
        dict(type='response.output_text.delta',delta='lo'),
        dict(type='response.completed',response=example())))
    deltas=[]
    result=transport.stream_chat('https://api.example/v1/responses','secret','m',[],on_delta=lambda t,r:deltas.append((t,r)))
    assert result['text']=='hello' and result['reasoning']=='think' and not result['truncated']
    assert result['usage']['prompt_tokens']==5 and result['finish_reason']=='stop'
    assert deltas==[('think',True),('hel',False),('lo',False)] and reply.closed


def test_stream_without_response_terminal_is_never_complete(monkeypatch):
    install(monkeypatch,sse(dict(type='response.output_text.delta',delta='partial')))
    result=transport.stream_chat('https://api.example/v1/responses','secret','m',[])
    assert result['truncated'] and result['finish_reason'] is None


def test_failed_event_is_typed_and_closes_connection(monkeypatch):
    _,reply=install(monkeypatch,sse(dict(type='response.failed',response=dict(error=dict(message='failed')))))
    with pytest.raises(oc.ApiError): transport.stream_chat('https://api.example/v1/responses','secret','m',[])
    assert reply.closed


def test_cancellation_happens_before_any_request(monkeypatch):
    calls,_=install(monkeypatch,b'')
    with pytest.raises(oc.Cancelled):
        transport.stream_chat('https://api.example/v1/responses','secret','m',[],cancel_cb=lambda:True)
    assert calls==[]


def test_output_bound_before_json_parse(monkeypatch):
    _,reply=install(monkeypatch,b'x'*(transport.MAX_RESPONSE_BYTES+1))
    with pytest.raises(oc.TransportError): transport.complete_chat('https://api.example/v1/responses','secret','m',[])
    assert reply.closed


@pytest.mark.parametrize('content',[dict(type='input_image',image_url='https://example.invalid'),['image'],None])
def test_text_only_input_does_not_add_image_authority(content):
    with pytest.raises(ValueError): transport.build_body('m',[dict(role='user',content=content)])


def test_explicit_protocol_and_model_list_preserve_existing_defaults(monkeypatch,tmp_path):
    from tests.py.llm.api_cases import references
    with references(tmp_path) as modules:
        providers=modules['providers']
        monkeypatch.setattr(providers,'get_provider',lambda pid:dict(transport='openai',models_path='/models'))
        monkeypatch.setattr(providers.api_keys,'get_base_url',lambda pid:'https://api.example/v1/responses' if pid=='selected' else 'https://api.example/v1')
        assert providers.transport_for('selected')=='responses'
        assert providers.models_url('selected')=='https://api.example/v1/models'
        assert providers.transport_for('old')=='openai'


def test_terminal_incomplete_and_refusal_are_not_successful_completion(monkeypatch):
    obj=example('incomplete'); obj['incomplete_details']=dict(reason='max_output_tokens')
    install(monkeypatch,json.dumps(obj).encode())
    assert transport.complete_chat('https://api.example/v1/responses','s','m',[])['finish_reason']=='length'
    obj=example(); obj['output'][0]['content']=[dict(type='refusal',refusal='No')]
    install(monkeypatch,json.dumps(obj).encode())
    assert transport.complete_chat('https://api.example/v1/responses','s','m',[])['finish_reason']=='content_filter'


def test_remote_tool_call_is_not_a_text_command(monkeypatch):
    obj=example(); obj['output']=[dict(type='function_call',name='write',arguments='{}')]
    install(monkeypatch,json.dumps(obj).encode())
    with pytest.raises(oc.TransportError): transport.complete_chat('https://api.example/v1/responses','s','m',[])


@pytest.mark.parametrize('damage',['output','item','content','part','text','usage','summary'])
def test_malformed_provider_shapes_are_typed(monkeypatch,damage):
    obj=example()
    if damage=='output': obj['output']='not-a-list'
    if damage=='item': obj['output']=[3]
    if damage=='content': obj['output'][0]['content']={}
    if damage=='part': obj['output'][0]['content']=[None]
    if damage=='text': obj['output'][0]['content'][0]['text']={}
    if damage=='usage': obj['usage']=[1]
    if damage=='summary': obj['output']=[dict(type='reasoning',summary=[None])]
    install(monkeypatch,json.dumps(obj).encode())
    with pytest.raises(oc.TransportError): transport.complete_chat('https://api.example/v1/responses','s','m',[])


def test_reader_queue_is_bounded_and_cancel_releases_blocked_producer():
    import threading
    stopped=threading.Event(); events=transport._Events(stopped)
    for i in range(8): events.put(i)
    started=threading.Event()
    def produce(): started.set(); events.put('overflow')
    worker=threading.Thread(target=produce,daemon=True)
    worker.start(); assert started.wait(1)
    stopped.set(); worker.join(1)
    assert not worker.is_alive() and events.qsize()==8
