"""Consumer-owned port boundary, no adapter/runtime imports."""
import errno
from types import SimpleNamespace
import pytest
from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from python.modules.scene_model.tree import app


@pytest.mark.parametrize('exc,kind', [(FileNotFoundError(),'not_found'),(PermissionError(),'invalid_input'),(OSError(errno.EFBIG,'host secret'),'invalid_input')])
def test_declared_reader_refusals_are_typed(exc, kind):
    class Reader:
        def read_raw(self, path):
            assert path == 'scenes/a.tscn'
            raise exc
    ctx = SimpleNamespace(port=lambda name: Reader(), path_policy=PathPolicy('.'))
    with pytest.raises(AppError) as got:
        app.call('scene', {'path':'res://scenes/a.tscn'}, ctx)
    assert got.value.kind == kind and 'host secret' not in str(got.value)


def test_unknown_tool_is_not_dispatched():
    with pytest.raises(AppError) as got:
        app.call('node_info', {}, None)
    assert got.value.kind == 'unknown_tool'


def test_include_sources_reads_linked_scene_and_reports_missing_without_writing(tmp_path):
    project = tmp_path
    (project / 'derived.tscn').write_text(
        '[gd_scene format=3]\n'
        '[ext_resource type="PackedScene" path="res://base.tscn" id="1"]\n'
        '[node name="Mounted" instance=ExtResource("1")]\n', encoding='utf-8')
    (project / 'base.tscn').write_text(
        '[gd_scene format=3]\n[node name="Base" type="Node"]\n'
        '[node name="Child" type="Node" parent="."]\n', encoding='utf-8')
    before = {path.name: path.read_bytes() for path in project.iterdir()}
    class Reader:
        def read_raw(self, rel):
            return (project / rel).read_bytes()
    ctx = SimpleNamespace(port=lambda name: Reader(),
                          path_policy=PathPolicy(project))
    result = app.call('scene', {'path': 'derived.tscn', 'include_sources': True}, ctx)
    assert [node['path'] for node in result['nodes']] == ['Mounted', 'Mounted/Child']
    assert result['nodes'][0]['origin'] == 'instance'
    assert result['nodes'][1]['origin'] == 'inherited'
    assert result['provenance']['runtime']['tool'] == 'inspect_runtime'
    assert {path.name: path.read_bytes() for path in project.iterdir()} == before

    missing = project / 'missing_root.tscn'
    missing.write_text(
        '[gd_scene format=3]\n'
        '[ext_resource type="PackedScene" path="res://ghost.tscn" id="1"]\n'
        '[node name="Mounted" instance=ExtResource("1")]\n', encoding='utf-8')
    result = app.call('scene', {'path': 'missing_root.tscn', 'include_sources': True}, ctx)
    assert result['nodes'][0]['source_status'] == 'missing'
    assert result['provenance']['sources'][-1]['status'] == 'missing'
