"""Bounded MCP newline JSON-RPC transport; no network or second dispatcher."""
import json
import math
from contextlib import redirect_stdout
from pathlib import Path
import sys
from .server import McpServer

MAX_LINE=1_000_000
MAX_DEPTH=64

def finite_json(raw):
    def reject(value):raise ValueError('Nonfinite JSON')
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):raise ValueError('Duplicate JSON key')
        return result
    body=json.loads(raw,parse_constant=reject,object_pairs_hook=unique);pending=[(body,0)]
    while pending:
        value,depth=pending.pop()
        if depth>MAX_DEPTH or isinstance(value,float) and not math.isfinite(value):raise ValueError('JSON limits')
        if isinstance(value,dict):pending.extend((item,depth+1) for item in value.values())
        elif isinstance(value,list):pending.extend((item,depth+1) for item in value)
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
    parser=argparse.ArgumentParser(description='Godot Agent MCP over local stdio')
    parser.add_argument('--project',required=True);parser.add_argument('--state',required=True)
    args=parser.parse_args(argv)
    if callable(getattr(sys.stderr,'reconfigure',None)):
        sys.stderr.reconfigure(encoding='utf-8',errors='backslashreplace')
    try:
        root=Path(args.project).resolve();state=Path(args.state).resolve();source=Path(__file__).parents[3].resolve()
        if any(state==owner or owner in state.parents for owner in (root,source)):raise ValueError('External profile required')
        with redirect_stdout(sys.stderr):
            ports=default_ports(str(root),state_dir=str(state),profile='cli')
            agent=build_agent(str(root),ports=ports)
            modeling=modeling_bridge(agent,ports)
            graphics=graphics_bridge(agent,ports)
            animation=animation_bridge(agent,ports)
    except (OSError,ValueError):parser.exit(2,'MCP startup refused: invalid project or external profile\n')
    try:serve_stdio(agent,modeling=modeling,graphics=graphics,animation=animation)
    except BrokenPipeError:return 0
    finally:
        if modeling:modeling.close()
        if graphics:graphics.close()
        if animation:animation.close()
    return 0

if __name__=='__main__':raise SystemExit(main())
