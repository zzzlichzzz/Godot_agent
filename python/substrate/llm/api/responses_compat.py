"""Text-only Responses wire adapter; execution stays in the existing API backend."""
import json
import queue
import threading
import time

from python.substrate.llm.api import openai_compat as oc

MAX_RESPONSE_BYTES=4*1024*1024


class _Events(queue.Queue):
    """Bound the shared reader's queued bytes and release it on cancellation."""
    def __init__(self,stopped):
        super().__init__(maxsize=8)
        self.stopped=stopped

    def put(self,item,block=True,timeout=None):
        while not self.stopped.is_set():
            try: return super().put(item,timeout=.1)
            except queue.Full: continue


def build_body(model,messages,max_tokens=None,temperature=None,stream=True,**unused):
    if unused.get('extra_body') or unused.get('stop'):
        raise ValueError('Responses text adapter does not accept extra tools or remote state')
    rows=[]
    for row in messages:
        if (not isinstance(row,dict) or row.get('role') not in ('system','developer','user','assistant')
                or not isinstance(row.get('content'),str)):
            raise ValueError('Responses input must be ordinary text messages')
        rows.append(dict(role=row['role'],content=row['content']))
    body=dict(model=model,input=rows,stream=bool(stream),store=False)
    if max_tokens: body['max_output_tokens']=int(max_tokens)
    if temperature is not None: body['temperature']=float(temperature)
    if len(json.dumps(body,ensure_ascii=False).encode('utf-8'))>MAX_RESPONSE_BYTES:
        raise ValueError('Responses input exceeds the bounded text budget')
    return body


def _endpoint(base):
    if not isinstance(base,str) or not base.rstrip('/').endswith('/responses'):
        raise ValueError('Responses requires an explicitly selected /responses endpoint')
    return base.rstrip('/')


def _response(obj):
    if not isinstance(obj,dict): raise oc.TransportError('Malformed Responses result')
    error=oc.error_in_event(obj)
    if error is not None: raise error
    status=obj.get('status')
    if status not in ('completed','incomplete'):
        raise oc.ApiError('Responses request did not complete: '+str(status))
    output=obj.get('output')
    if not isinstance(output,list): raise oc.TransportError('Malformed Responses output')
    text=[]; reasoning=[]; refusal=False
    for item in output:
        if not isinstance(item,dict): raise oc.TransportError('Malformed Responses item')
        if item.get('type')=='reasoning':
            summary=item.get('summary') or []
            if not isinstance(summary,list) or any(not isinstance(p,dict) for p in summary):
                raise oc.TransportError('Malformed Responses reasoning summary')
            reasoning.extend(part.get('text','') for part in summary if part.get('type')=='summary_text')
        elif item.get('type')=='message':
            parts=item.get('content')
            if not isinstance(parts,list): raise oc.TransportError('Malformed Responses content')
            for part in parts:
                if not isinstance(part,dict): raise oc.TransportError('Malformed Responses content part')
                if part.get('type')=='output_text': text.append(part.get('text',''))
                elif part.get('type')=='refusal':
                    text.append(part.get('refusal','')); refusal=True
                else: raise oc.TransportError('Unsupported non-text Responses output')
        else: raise oc.TransportError('Responses did not return a text message')
    usage=obj.get('usage') or {}
    details=obj.get('incomplete_details') or {}
    if (not isinstance(usage,dict) or not isinstance(details,dict)
            or any(not isinstance(value,str) for value in text+reasoning)):
        raise oc.TransportError('Malformed Responses text or usage')
    reason=details.get('reason')
    finish='content_filter' if refusal or reason=='content_filter' else 'length' if status=='incomplete' else 'stop'
    return dict(text=''.join(text),reasoning=''.join(reasoning),finish_reason=finish,
        usage=dict(prompt_tokens=usage.get('input_tokens'),completion_tokens=usage.get('output_tokens'),
            total_tokens=usage.get('total_tokens')),model=obj.get('model',''))


def complete_chat(base_url,api_key,model,messages,max_tokens=None,temperature=None,
        extra_headers=None,proxy=None,connect_timeout=oc.DEFAULT_CONNECT_TIMEOUT,**extra):
    body=build_body(model,messages,max_tokens,temperature,stream=False,**extra)
    started=time.monotonic()
    response=oc._open(_endpoint(base_url),api_key,extra_headers,proxy,body,'application/json',connect_timeout)
    try: raw=response.read(MAX_RESPONSE_BYTES+1)
    finally: response.close()
    if len(raw)>MAX_RESPONSE_BYTES: raise oc.TransportError('Responses output budget exceeded')
    try: obj=json.loads(raw)
    except (ValueError,UnicodeError): raise oc.TransportError('Malformed Responses JSON') from None
    return dict(_response(obj),elapsed=time.monotonic()-started)


def stream_chat(base_url,api_key,model,messages,max_tokens=None,temperature=None,
        extra_headers=None,proxy=None,connect_timeout=oc.DEFAULT_CONNECT_TIMEOUT,
        silence_timeout=oc.DEFAULT_SILENCE_TIMEOUT,cancel_cb=None,on_delta=None,**extra):
    if cancel_cb is not None and cancel_cb(): raise oc.Cancelled()
    body=build_body(model,messages,max_tokens,temperature,**extra)
    started=time.monotonic()
    response=oc._open(_endpoint(base_url),api_key,extra_headers,proxy,body,'text/event-stream',connect_timeout)
    oc._set_socket_timeout(response,silence_timeout+30)
    stopped=threading.Event(); chunks=_Events(stopped)
    oc._spawn_reader(response,chunks,stopped)
    text=[]; reasoning=[]; final=None; count=0; total=0; pending=b''
    last=time.monotonic()
    try:
        while final is None:
            if cancel_cb is not None and cancel_cb(): raise oc.Cancelled()
            try: item=chunks.get(timeout=.25)
            except queue.Empty:
                if time.monotonic()-last>silence_timeout: raise oc.TransportError('Responses stream timed out')
                continue
            if item is None: break
            if isinstance(item,Exception): raise oc.TransportError('Responses connection interrupted')
            total+=len(item)
            if total>MAX_RESPONSE_BYTES: raise oc.TransportError('Responses stream budget exceeded')
            last=time.monotonic(); pending+=item
            lines,pending=oc.split_sse_lines(pending)
            for line in lines:
                kind,data=oc.parse_sse_line(line)
                if kind!='data': continue
                try: event=json.loads(data)
                except ValueError: raise oc.TransportError('Malformed Responses event') from None
                if not isinstance(event,dict): raise oc.TransportError('Malformed Responses event')
                count+=1
                event_type=event.get('type','')
                if event_type in ('error','response.failed'):
                    failure=event.get('response',event)
                    raise oc.error_in_event(failure) or oc.ApiError('Responses request failed')
                if event_type in ('response.completed','response.incomplete'):
                    final=_response(event.get('response'))
                    break
                is_reasoning=event_type=='response.reasoning_summary_text.delta'
                if event_type=='response.output_text.delta' or is_reasoning:
                    delta=event.get('delta')
                    if not isinstance(delta,str): raise oc.TransportError('Malformed Responses text delta')
                    (reasoning if is_reasoning else text).append(delta)
                    if on_delta is not None: on_delta(delta,is_reasoning)
    finally:
        stopped.set(); oc._force_close(response)
    content=''.join(text)
    if final is not None and content and content!=final['text']:
        raise oc.TransportError('Responses terminal content differs from streamed text')
    return dict(text=content if text else (final or {}).get('text',''),
        reasoning=''.join(reasoning) if reasoning else (final or {}).get('reasoning',''),
        finish_reason=(final or {}).get('finish_reason'),usage=(final or {}).get('usage'),
        model=(final or {}).get('model') or model,events=count,elapsed=time.monotonic()-started,
        truncated=final is None)
