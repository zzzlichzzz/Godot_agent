"""The new internal owner's real corpus must not silently fall through replay."""
import json
from pathlib import Path
import subprocess
import sys


def test_compiler_has_four_executed_public_port_corpus_cases():
    root=Path(__file__).resolve().parents[3]
    result=subprocess.run([sys.executable,'tools/snapshot_diff.py','modeling.compiler','--json'],
        cwd=root,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
    assert result.returncode==0,result.stdout+result.stderr
    report=json.loads(result.stdout.strip().splitlines()[-1])
    assert report['status']=='ok' and '4' in report['detail'],report
