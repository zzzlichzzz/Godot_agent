"""Windows console interrupt at the real entrypoint, including an in-flight HTTP model call."""
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import threading
import time
from urllib.request import build_opener, ProxyHandler, Request

import pytest


CHILD = '''
import ctypes,os,signal,sys,threading,time
from pathlib import Path
from python.channels.http.exe_bootstrap import main
from python.substrate.assistant.chat_gateway import ChatGateway
base=Path(sys.argv[1]);state=base/'state'; project=base/'project'
def model(*args,**kw):
    (base/'in-model').touch();time.sleep(20)
    return dict(text='OK',raw='OK',action=None,done=True,finish_reason='stop')
ChatGateway.send=model
# Map CTRL_BREAK to the same Python interruption as Ctrl+C, as in the reported test.
signal.signal(signal.SIGBREAK,signal.default_int_handler)
def interrupt():
    if sys.stdin.buffer.read(1)!=b'!':return
    ids=(ctypes.c_uint32*4)(); k=ctypes.windll.kernel32
    assert k.GetConsoleProcessList(ids,4)==1 and ids[0]==os.getpid()
    (base/'signalled').write_text(str(time.perf_counter()));assert k.GenerateConsoleCtrlEvent(1,0)
threading.Thread(target=interrupt,daemon=True).start()
sys.exit(main(['--project',str(project),'--state',str(state)]))
'''


@pytest.mark.needs_live
@pytest.mark.skipif(os.name!='nt',reason='Windows console event')
@pytest.mark.parametrize('busy',[False,True],ids=['idle','awaiting-model'])
def test_console_stop_releases_listener_without_waiting_for_model(tmp_path,busy):
    project=tmp_path/'project';project.mkdir();(project/'project.godot').write_text('config_version=5\n')
    state=tmp_path/'state';state.mkdir();ep=state/'http_endpoint.json'; log=tmp_path/'startup.log'
    # A Windows venv executable is a launcher plus a child interpreter. This
    # probe deliberately owns exactly one process in its new console, so start
    # the actual interpreter while retaining the current environment's packages.
    interpreter = getattr(sys, '_base_executable', None) or sys.executable
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(dict.fromkeys(
        sysconfig.get_path(name) for name in ('purelib', 'platlib')))
    with log.open('wb') as out:
        p=subprocess.Popen([interpreter,'-c',CHILD,str(tmp_path)],stdin=subprocess.PIPE,stdout=out,stderr=out,env=env,
                           creationflags=subprocess.CREATE_NEW_CONSOLE,cwd=Path(__file__).resolve().parents[3])
        def await_ready(check,timeout):
            end=time.monotonic()+timeout
            while not check() and p.poll() is None and time.monotonic()<end:time.sleep(.03)
            assert check(),log.read_text('utf-8',errors='replace')[-1200:]
        try:
            await_ready(lambda:b'"endpoint": {' in log.read_bytes(),20)
            owner=json.loads(ep.read_bytes());assert owner['pid']==p.pid
            url=f'http://127.0.0.1:{owner["port"]}'
            http=build_opener(ProxyHandler({}));assert json.load(http.open(url+'/health',timeout=4))['ok']
            if busy:
                def post():
                    headers={'Content-Type':'application/json','X-Agent-Token':(state/'godot_agent_token.txt').read_text()}
                    req=Request(url+'/chat',b'{"prompt":"hello"}',headers=headers)
                    try:http.open(req,timeout=25).close()
                    except OSError:pass  # An interrupted request need not deliver a response.
                threading.Thread(target=post,daemon=True).start();await_ready((tmp_path/'in-model').exists,10)
            p.stdin.write(b'!');p.stdin.flush();started=tmp_path/'signalled';await_ready(started.exists,4)
            assert p.wait(timeout=5)==0 and not ep.exists()
            elapsed=time.perf_counter()-float(started.read_text());print(f'console stop busy={busy}: {elapsed:.2f}s')
            assert elapsed<5
        finally:
            if p.poll() is None:p.kill();p.wait()
            p.stdin.close()
