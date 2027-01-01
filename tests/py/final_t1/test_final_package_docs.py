"""Keep startup/safety contracts on the linked current guides (ADR-0101)."""
import shlex
from pathlib import Path
import re
import pytest
from python.channels.cli.main import parser
ROOT=Path(__file__).resolve().parents[3]
PREFIX='python -m python.channels.cli.main '

def linked(source,href):
    path=ROOT/source
    text=path.read_text(encoding='utf-8')
    assert re.search(r'\]\('+re.escape(href)+r'(?:#[^)]*)?\)',text), (source,href)
    destination=(path.parent/href).resolve()
    assert destination.is_relative_to(ROOT.resolve()) and destination.exists()
    return destination.read_text(encoding='utf-8') if destination.is_file() else ''

def commands(text):
    commands=[]
    for line in text.splitlines():
        if line.startswith(PREFIX):
            args=shlex.split(line)[3:]
            assert '--project' in args
            assert '--state-dir' in args, 'all startup examples require explicit external state'
            row=parser().parse_args(args)
            assert row.project=='$project' and row.state_dir=='$state'
            commands.append(row)
    assert {row.command for row in commands}>={'health','tools','chat','repl','turn','plan','confirm','rollback'}
    assert {row.approve for row in commands if row.command=='confirm'}=={True,False}
    return commands

def test_documented_cli_startup_matches_actual_parser_and_external_state():
    text=linked('README.md','docs/clients.md')
    commands(text)
    assert "$state = Join-Path $env:LOCALAPPDATA" in text

@pytest.mark.parametrize('change',('missing-state','different-state','different-project','missing-rollback'))
def test_cli_examples_reject_incomplete_or_mixed_startup(change):
    text=linked('README.md','docs/clients.md')
    commands(text)
    if change=='missing-state':
        text=text.replace('--state-dir "$state" ','',1)
    elif change=='different-state':
        text=text.replace('--state-dir "$state"','--state-dir "other-state"',1)
    elif change=='different-project':
        text=text.replace('--project "$project"','--project "other-project"',1)
    else:
        text='\n'.join(line for line in text.splitlines()
                       if not (line.startswith(PREFIX) and ' rollback ' in line))
    with pytest.raises(AssertionError):commands(text)

def test_documented_write_boundary_is_explicit_and_keeps_K1_read_only():
    text=linked('README.md','docs/clients.md')
    for token in ('assistant_plan','assistant_confirm','assistant_rollback','assistant_turn',
                  'plan_id','digest','entry_id','--approve','--reject','USER_CONFIRMED',
                  'read-only `chat`','единственный executor','конфликт'):
        assert token in text,token

def test_documentation_reports_native_reference_and_unverified_gaps_truthfully():
    text=linked('README.md','docs/clients.md')
    for token in ('GODOT_AGENT_GODOT_BIN','GODOT_AGENT_STATE_DIR','127.0.0.1','http_endpoint.json',
                  'python.channels.mcp.stdio','byte/SHA','не является доказательством provider/browser live'):
        assert token in text,token
    assert 'после `--approve`, но до ответа' in text
    assert 'незавершённое применение восстанавливается по WAL' in text
    assert 'не затирает их' in text
    development=linked('docs/clients.md','development.md')
    progress=linked('docs/clients.md','PROGRESS.md')
    linked('docs/clients.md','release-manual-checklist.md')
    for token in ('quick','full','release','Windows','Linux','native_complete'):
        assert token in development
    assert re.search(r'WinError\s*1314',progress)
    maintenance=linked('README.md','docs/README.md')
    assert 'история, не текущая очередь' in maintenance
    assert 'учёт покрытия, а не очередь задач' in maintenance
    linked('docs/README.md','tests-map.md')
    linked('docs/README.md','../RULES.md')
    linked('docs/README.md','../contract/capabilities/')
