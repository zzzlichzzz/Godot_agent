"""Production discovery/activation and replay lanes, not an alternate dispatcher."""
from pathlib import Path

from python.runtime.bootstrap import build_agent, default_ports
from python.runtime.module_loader import discover


def test_real_discovery_and_core_port_without_editor(tmp_path):
    loaded, failed = discover()
    found = [item for item in loaded if item.spec.id == 'modeling.editor']
    assert len(found) == 1 and not any(row.get('module')=='modeling.editor' for row in failed)
    project = tmp_path/'project'
    project.mkdir()
    (project/'project.godot').write_text('config_version=5\n', encoding='utf-8')
    ports = default_ports(str(project), 'test', state_dir=str(tmp_path/'state'))
    agent = build_agent(project_root=str(project), profile='test', ports=ports)
    assert 'modeling.editor' not in agent.disabled()
    core = ports['modeling_core']
    document, _ = core.apply(core.new('m'), [dict(op='add',id='b',type='box')], 'add')
    assert core.read(document)['triangles'] == 12
    assert core.diagnose(document)['valid']
    assert core.meshes(document, ['b'])['meshes'][0]['id'] == 'b'
    assert found[0].spec.provides_tools == ()  # the pure core, unlike workspace, has no tools
    assert agent.call('modeling_workspace',dict(action='list'))['kind'] == 'unavailable'


def test_reference_lane_executes_all_independent_cases():
    from tools.corpus_replay import corpus_routes
    from tools.snapshot_diff import _difference
    folder = Path(__file__).resolve().parents[3]/'fixtures/corpus/modeling/editor'
    @corpus_routes(_difference)
    def ordinary(*_args):
        raise AssertionError('internal corpus was sent to public tools')
    total, passed, failures = ordinary({}, folder, {'editor'})
    assert (total, passed, failures) == (7, 7, [])
