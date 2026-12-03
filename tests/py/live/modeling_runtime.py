"""Shutdown only a test-owned runtime; also reap a Windows onefile process tree."""
import json
import os
from pathlib import Path
import subprocess
from urllib.request import Request


def stop_owned_runtime(proc, state, http):
    state=Path(state)
    endpoint=state/'http_endpoint.json'
    try:
        if endpoint.exists():
            address=json.loads(endpoint.read_text('utf-8'))
            if address.get('host')!='127.0.0.1':
                raise ValueError('nonlocal test endpoint')
            token=(state/'godot_agent_token.txt').read_text('utf-8').strip()
            request=Request('http://127.0.0.1:'+str(address['port'])+'/server/shutdown',b'{}',
                headers={'X-Agent-Token':token,'Content-Type':'application/json'})
            with http.open(request,timeout=10):
                pass
    except (OSError,ValueError,KeyError):
        pass
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        # Popen's live handle proves this is still our process, not a reused PID.
        if proc.poll() is None:
            if os.name=='nt':
                subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],
                    capture_output=True,timeout=15,check=False)
            else:
                proc.kill()
        proc.wait(timeout=10)
