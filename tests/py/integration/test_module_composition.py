"""Startup faults must leave unrelated tools callable, including after a cold import."""
from dataclasses import replace
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from python.kernel.module_spec import ModuleSpec
from python.kernel.tool_spec import ToolSpec
from python.runtime import bootstrap, module_loader
from python.runtime.module_loader import LoadedModule
from tools import gen_contract


def feature(name, tool=None, contributions=(), **kw):
    tools = (ToolSpec(tool, tool, {'type': 'object'}, {}),) if tool else ()
    spec = ModuleSpec(id='demo.' + name, provides_tools=tuple(t.name for t in tools),
                      entrypoints={'call': lambda *_: name}, **kw)
    return LoadedModule(spec, tools, None, contributions)


def agent(items, monkeypatch, tmp_path, **settings):
    monkeypatch.setattr(bootstrap, 'discover', lambda: (items, []))
    monkeypatch.setattr(bootstrap, 'owners', lambda: {})
    return bootstrap.build_agent(tmp_path, ports={'journal': object()}, settings=settings)


def test_cold_start_missing_folder_and_broken_import(tmp_path):
    root = Path(__file__).resolve().parents[3]
    stage = tmp_path / 'source'
    shutil.copytree(root / 'python', stage / 'python', ignore=shutil.ignore_patterns('dist', '__pycache__', 'tests'))
    shutil.copytree(root / 'contract', stage / 'contract')
    (stage / 'editor/core').mkdir(parents=True)
    shutil.copy2(root / 'editor/core/project_file_io.gd', stage / 'editor/core/project_file_io.gd')
    shutil.rmtree(stage / 'python/modules/verification/gd_lint')
    (stage / 'python/modules/project_text/read/tools.py').write_text('raise ImportError("broken feature")\n')
    probe = '''from python.runtime.bootstrap import build_agent
from pathlib import Path
project = Path('../project'); project.mkdir(); (project/'hello.gd').write_text('extends Node')
a = build_agent(project_root=project, state_dir='../state')
for tool in ('gd_lint','read','node_rename_preview','node_reparent_preview'):
    assert a.call(tool,{})['kind']=='unavailable', (tool,a.disabled())
assert a.disabled()['verification.gd_lint']=='module_missing'
assert 'broken feature' in a.disabled()['project_text.read']
assert 'dependency_unavailable' in a.disabled()['scene_model.node_reparent']
assert a.call('not_shipped',{})['kind']=='unknown_tool'
healthy = a.call('tree',{})
assert healthy['ok'], healthy
assert 'hello.gd' in str(healthy['result'])
'''
    subprocess.run([sys.executable, '-B', '-c', probe], cwd=stage, check=True, timeout=40)


def test_missing_apply_disables_file_refactor_before_preparation(tmp_path):
    client = bootstrap.build_agent(tmp_path, profile='test', state_dir=tmp_path.parent / 'state',
                                   settings={'disabled_modules': ['editing.write_apply']})
    for owner in ('editing.file_refactor', 'editing.resource_ops', 'editing.split_py', 'assistant.write'):
        assert 'editing.write_apply' in client.disabled()[owner]
    assert client.call('assistant_plan', {})['kind'] == 'unavailable'
    assert client.call('tree', {})['ok']


def test_optional_project_read_only_disables_brief(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'AGENT_ARCHITECTURE.md').write_text('Independent brief', encoding='utf-8')
    for disabled in ([], ['project_text.read']):
        client = bootstrap.build_agent(project, profile='test', state_dir=tmp_path / 'state',
                                       settings={'disabled_modules': disabled})
        reply = client.call('context', {'sections': ['project', 'architecture', 'tools']})
        assert reply['ok'], reply
        result = reply['result']
        assert {'project', 'tools'} <= result['sections'].keys()
        if disabled:
            assert 'architecture' not in result['sections']
            assert result['unavailable'] == [{'name': 'architecture', 'reason': 'no_module'}]
        else:
            assert result['sections']['architecture']['summary'] == 'Independent brief'


def test_http_discovers_and_installs_features_once(tmp_path, monkeypatch):
    from python.channels.http.session import HttpSession
    from python.runtime.http_services import build_http_agent
    calls = []
    for name in ('discover', 'install_feature_ports'):
        def count(*args, fn=getattr(bootstrap, name), name=name, **kwargs):
            calls.append(name)
            return fn(*args, **kwargs)
        monkeypatch.setattr(bootstrap, name, count)
    project = tmp_path / 'project'
    project.mkdir()
    session = HttpSession()
    monkeypatch.setenv('GODOT_AGENT_DISABLED_MODULES', 'project_text.read')
    agent = build_http_agent(project, tmp_path / 'state', session)
    assert calls == ['discover', 'install_feature_ports']
    assert 'project_text.read' in agent.disabled()
    assert not session.gateway.valid_read_proposal(dict(action='read_file', path='res://hero.gd'))
    assert session.gateway.valid_read_proposal(dict(action='list_files'))


def test_cold_start_without_each_implemented_module(tmp_path):
    """No warm import cache or configured disable can hide a hard dependency."""
    root = module_loader.ROOT
    stage = tmp_path / 'stage'
    stage.mkdir()
    shutil.copy2(root / 'plugin.cfg', stage)
    shutil.copytree(root / 'python', stage / 'python', ignore=shutil.ignore_patterns('dist', '__pycache__', 'tests'))
    shutil.copytree(root / 'contract', stage / 'contract')
    (stage / 'editor/core').mkdir(parents=True)
    shutil.copy2(root / 'editor/core/project_file_io.gd', stage / 'editor/core')
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'hello.gd').write_text('extends Node\n')
    implemented, failed = module_loader.discover()
    assert implemented and not failed
    probe = '''
import io, json, sys
from pathlib import Path
from python.runtime.bootstrap import build_agent
from python.runtime.module_loader import discover
owner, fault, tool, *dependents = sys.argv[1:]
project = Path('../project').resolve()
state = Path('../state').resolve()
loaded, errors = discover()
assert owner not in {item.spec.id for item in loaded}
assert all(e['module'] in dependents for e in errors), errors
if fault == 'broken':
    assert any(e['module'] == owner and 'broken usage import' in e['reason'] for e in errors)
args = {} if tool == 'tree' else {'path':'res://hello.gd'}
agent = build_agent(project, profile='cli', state_dir=state)
answer = agent.call(tool, args)
assert answer['ok'] and ('hello.gd' in str(answer) or 'extends Node' in str(answer)), (owner, answer)
if owner == 'code_intel.usages':
    from python.channels.http.session import HttpSession
    from python.channels.mcp.stdio import serve_stdio
    from python.runtime.http_services import build_http_agent
    http = build_http_agent(project, state, HttpSession())
    for client in (http, agent):
        assert client.call('usages', {})['kind'] == 'unavailable'
        assert client.call('write_preview', {})['kind'] == 'unavailable'
        assert client.call('tree', {})['ok']
    output = io.StringIO()
    request = dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='tree', arguments={}))
    serve_stdio(agent, io.StringIO(json.dumps(request)+'\\n'), output)
    assert 'hello.gd' in str(json.loads(output.getvalue())['result'])
'''
    def check(spec, fault):
        tool = 'read' if 'tree' in spec.provides_tools else 'tree'
        # A dependent importing its provider's public API may fail during discovery.
        affected = {spec.id}
        while more := {i.spec.id for i in implemented if affected.intersection(i.spec.requires)} - affected:
            affected.update(more)
        run = subprocess.run([sys.executable, '-B', '-c', probe, spec.id, fault, tool, *sorted(affected)], cwd=stage,
                             capture_output=True, timeout=60)
        assert run.returncode == 0, (spec.id, fault, run.stderr.decode('utf8', 'replace'))

    for item in sorted(implemented, key=lambda i: i.spec.id != 'code_intel.usages'):
        folder = stage / 'python/modules' / item.spec.id.replace('.', '/')
        removed = folder.rename(tmp_path / 'absent')
        try:
            check(item.spec, 'missing')
        finally:
            removed.rename(folder)
        if item.spec.id == 'code_intel.usages':
            core = folder / 'domain/core.py'
            original = core.read_bytes()
            try:
                core.write_bytes(b'raise ImportError("broken usage import")\n')
                check(item.spec, 'broken')
            finally:
                core.write_bytes(original)


@pytest.mark.parametrize('fault,reason', [({'kernel_api': '^2'}, 'incompatible_kernel_api'),
    ({'godot': '^5.0'}, 'incompatible_godot'), ({'requires_ports': ('absent',)}, 'нет портов'),
    ({'environment': 'editor'}, 'нужен профиль'), ({}, 'disabled_modules')])
def test_transitive_unavailable_even_when_provider_discovered_last(fault, reason, tmp_path, monkeypatch):
    items = [feature('consumer', 'top_tool', requires=('demo.middle',)),
             feature('middle', 'mid_tool', requires=('demo.provider',)), feature('ok', 'ok_tool'),
             feature('provider', 'provider_tool', **fault)]
    a = agent(items, monkeypatch, tmp_path, disabled_modules=[] if fault else ['demo.provider'])
    assert a.call('ok_tool', {})['result'] == 'ok'
    assert reason in a.call('provider_tool', {})['hint']
    for tool in ('mid_tool', 'top_tool'):
        assert a.call(tool, {})['kind'] == 'unavailable' and 'dependency_unavailable' in a.call(tool, {})['hint']


def test_conflicts_cycles_and_contribution_aliases(tmp_path, monkeypatch):
    items = [feature('owner', 'base_tool'), feature('legacy', contributions=('old',), contributes_to=('demo.owner',)),
             feature('modern', contributions=('new',), contributes_to=('base_tool',)),
             feature('typo', 'bad_target', contributes_to=('missing',)),
             feature('left', 'cycle_left', requires=('demo.right',)), feature('right', 'cycle_right', requires=('demo.left',))]
    for name in ('one', 'two', 'three'):
        items.append(feature(name, 'duplicate', contributions=(name,), contributes_to=('base_tool',)))
    a = agent(items, monkeypatch, tmp_path)
    assert a.conflicts() == [{'tool':'duplicate', 'owners':['demo.one','demo.three','demo.two']}]
    assert a.call('duplicate', {})['kind'] == 'unavailable'
    assert a._registry.contributions('demo.owner') == a._registry.contributions('base_tool') == ('old','new')
    assert 'unknown_contribution_target' in a.call('bad_target', {})['hint']
    assert all('dependency_cycle' in a.disabled()['demo.' + n] for n in ('left', 'right'))
    for subset, msg in [(items[-3:]+items[:1], 'duplicate tool_name'), (items[:4], 'unknown contribution target')]:
        monkeypatch.setattr(module_loader, 'discover', lambda: (subset, []))
        with pytest.raises(ValueError, match=msg): gen_contract.rendered()


def test_recovery_only_for_active_module_and_context_per_agent(tmp_path, monkeypatch):
    called=[]
    item = feature('wal', 'wal_tool')
    item = replace(item, spec=replace(item.spec, entrypoints=dict(item.spec.entrypoints, recover=lambda *_: called.append('wal'))))
    with monkeypatch.context() as m:
        agent([item], m, tmp_path, disabled_modules='demo.wal'); assert not called
        agent([item], m, tmp_path); assert called == ['wal']
    first, second = [bootstrap.build_agent(tmp_path, profile='editor', state_dir=tmp_path / n) for n in ('a','b')]
    def section(a): return next(c for c in a._registry.contributions('context') if c.name == 'editor')
    left, right=section(first),section(second)
    assert left is not right and left._ctx.port('editor') is not right._ctx.port('editor')
    assert left.collect.__self__ is left and right.collect.__self__ is right


def test_writes_require_recovery_but_recovery_does_not_require_new_writes(tmp_path):
    def without(owner):
        return bootstrap.build_agent(tmp_path, state_dir=tmp_path/'state', settings={'disabled_modules':[owner]})
    a = without('editing.rollback')
    assert a.call('write_apply', {})['kind'] == a.call('split_apply', {})['kind'] == 'unavailable'
    assert 'write_rollback' in {tool['name'] for tool in without('editing.write_apply').tools()}


def test_faulty_port_factory_disables_only_its_branch(tmp_path, monkeypatch):
    def fail(_fs): raise RuntimeError('fixture adapter unavailable')
    items = [feature('provider', 'adapter_tool', port_factories={'adapter': fail}),
             feature('dependent', 'dependent_tool', requires=('demo.provider',)),
             feature('collision', 'collision_tool', port_factories={'fs': lambda _: None}),
             feature('unrelated', 'unrelated_tool', requires_ports=('fs',))]
    monkeypatch.setattr(bootstrap, 'discover', lambda: (items, []))
    monkeypatch.setattr(bootstrap, 'owners', lambda: {})
    a = bootstrap.build_agent(tmp_path, state_dir=tmp_path / 'state')
    assert 'fixture adapter unavailable' in a.disabled()['demo.provider']
    assert 'port factory conflict' in a.disabled()['demo.collision']
    assert a.disabled()['demo.dependent'] == 'dependency_unavailable: demo.provider'
    assert a.call('adapter_tool', {})['kind'] == 'unavailable'
    assert a.call('unrelated_tool', {})['result'] == 'unrelated'
