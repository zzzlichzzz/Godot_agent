"""Regression: timed-out onefile parents must not leave their owned worker alive."""
from types import SimpleNamespace
import subprocess

import pytest

from tests.py.live import modeling_runtime as runtime


class Process:
    pid=123456
    def __init__(self,alive=True):
        self.calls=0
        self.alive=alive
        self.killed=False
    def wait(self,timeout):
        self.calls+=1
        if self.calls==1:
            raise subprocess.TimeoutExpired('owned test process',timeout)
        return 0
    def poll(self):
        return None if self.alive else 0
    def kill(self):
        self.killed=True


@pytest.mark.parametrize('platform',['nt','posix'])
def test_force_cleanup_only_targets_live_owned_process_tree(tmp_path,monkeypatch,platform):
    commands=[]
    monkeypatch.setattr(runtime,'os',SimpleNamespace(name=platform))
    monkeypatch.setattr(runtime.subprocess,'run',lambda args,**kwargs:commands.append(args))
    process=Process()
    runtime.stop_owned_runtime(process,tmp_path,object())
    assert commands==([['taskkill','/PID','123456','/T','/F']] if platform=='nt' else [])
    assert process.killed==(platform!='nt')
    assert process.calls==2


def test_exit_race_never_targets_a_reused_pid(tmp_path,monkeypatch):
    def forbidden(*args,**kwargs):
        pytest.fail('must not signal a process after its owned handle has exited')
    monkeypatch.setattr(runtime.subprocess,'run',forbidden)
    process=Process(alive=False)
    runtime.stop_owned_runtime(process,tmp_path,object())
    assert not process.killed and process.calls==2
