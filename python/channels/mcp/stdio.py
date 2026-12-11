"""Bounded MCP newline JSON-RPC transport; no network or second dispatcher."""
import json
import math
from contextlib import redirect_stdout
from pathlib import Path
import sys
from .server import McpServer

MAX_LINE=8_388_608
MAX_DEPTH=64
MAX_JSON_NODES=650_000

def _preflight(raw):
    if isinstance(raw,str):quote,openers,closers,space='"','{[',']}',' \t\r\n,:'
    else:quote,openers,closers,space=34,(123,91),(125,93),(32,9,10,13,44,58)
    in_string=escaped=atom=False;depth=-1;nodes=0
    for char in raw:
        if in_string:
            if escaped:escaped=False
            elif char==92 or char=='\\':escaped=True
            elif char==quote:in_string=False
            continue
        if char==quote:
            nodes+=1;in_string=True;atom=False
        elif char in openers:
            nodes+=1;depth+=1;atom=False
            if depth>=MAX_DEPTH:raise ValueError('JSON limits')
        elif char in closers:
            depth-=1;atom=False
            if depth< -1:raise ValueError('JSON limits')
        elif char in space:atom=False
        elif not atom:nodes+=1;atom=True
        if nodes>MAX_JSON_NODES:raise ValueError('JSON limits')

def finite_json(raw):
    def reject(value):raise ValueError('Nonfinite JSON')
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):raise ValueError('Duplicate JSON key')
        return result
    _preflight(raw)
    body=json.loads(raw,parse_constant=reject,object_pairs_hook=unique);pending=[(iter((body,)),0)]
    while pending:
        values,depth=pending[-1]
        try:value=next(values)
        except StopIteration:pending.pop();continue
        if depth>MAX_DEPTH or isinstance(value,float) and not math.isfinite(value):raise ValueError('JSON limits')
        if isinstance(value,dict):pending.append((iter(value.values()),depth+1))
        elif isinstance(value,list):pending.append((iter(value),depth+1))
    return body

def serve_stdio(agent,input_stream=None,output_stream=None,modeling=None,graphics=None,animation=None):
    source=input_stream or sys.stdin.buffer;target=output_stream or sys.stdout
    with redirect_stdout(sys.stderr):
        _serve(agent,source,target,modeling,graphics,animation)

def _serve(agent,source,target,modeling=None,graphics=None,animation=None):
    server=McpServer(agent,modeling=modeling,graphics=graphics,animation=animation)
    while True:
        raw=source.readline(MAX_LINE+1)
        if not raw:break
        if len(raw)>MAX_LINE:
            while raw and not raw.endswith(b'\n'):raw=source.readline(MAX_LINE+1)
            reply=dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Request exceeds limit'))
        else:
            try:
                body=finite_json(raw)
                reply=server.handle(body)
            except (ValueError,TypeError,RecursionError):reply=dict(jsonrpc='2.0',id=None,error=dict(code=-32700,message='Invalid JSON-RPC request'))
        if reply is not None:
            target.write(json.dumps(reply,ensure_ascii=True,allow_nan=False)+'\n');target.flush()

def main(argv=None):
    import argparse
    from python.runtime.bootstrap import build_agent,default_ports
    from python.runtime.mcp_services import modeling_bridge,graphics_bridge,animation_bridge
    from python.runtime.installation import InstallationBusy, runtime_lease
    parser=argparse.ArgumentParser(description='Godot Agent MCP over local stdio')
    parser.add_argument('--project',required=True);parser.add_argument('--state',required=True)
    args=parser.parse_args(argv)
    if callable(getattr(sys.stderr,'reconfigure',None)):
        sys.stderr.reconfigure(encoding='utf-8',errors='backslashreplace')
    try:
        root=Path(args.project).resolve();state=Path(args.state).resolve();source=Path(__file__).parents[3].resolve()
        if any(state==owner or owner in state.parents for owner in (root,source)):raise ValueError('External profile required')
        with runtime_lease():
            with redirect_stdout(sys.stderr):
                ports=default_ports(str(root),state_dir=str(state),profile='cli',local_editor=True)
                agent=build_agent(str(root),profile='cli',ports=ports,local_editor=True)
                modeling=modeling_bridge(agent,ports)
                graphics=graphics_bridge(agent,ports)
                animation=animation_bridge(agent,ports)
            try:serve_stdio(agent,modeling=modeling,graphics=graphics,animation=animation)
            except BrokenPipeError:return 0
            finally:
                if modeling:modeling.close()
                if graphics:graphics.close()
                if animation:animation.close()
    except InstallationBusy:parser.exit(2,'MCP startup refused: installation is in use by the updater; retry after it completes\n')
    except (OSError,ValueError):parser.exit(2,'MCP startup refused: invalid project or external profile\n')
    return 0

if __name__=='__main__':raise SystemExit(main())
