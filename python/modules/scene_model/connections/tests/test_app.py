"""Read-only entrypoint against declared structural fake raw port."""
import errno
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy
from .. import app

ROOT=Path(__file__).resolve().parents[5]
CORPUS=ROOT/'fixtures/corpus/scene_model/connections'
CASES=[json.loads(p.read_bytes()) for p in sorted(CORPUS.glob('*.json')) if p.name!='manifest.json']


@pytest.mark.parametrize('case',CASES,ids=lambda c:c['id'])
def test_app_call_full_corpus_and_literal_refusals(case):
    class Reader:
        def read_raw(self,path):
            return (CORPUS/'project'/path).read_bytes()
    ctx=SimpleNamespace(path_policy=PathPolicy(),port=lambda name:Reader())
    if case['expect']['ok']:
        assert app.call('connections',case['args'],ctx)==case['expect']['result']
    else:
        with pytest.raises(AppError) as err:
            app.call('connections',case['args'],ctx)
        assert err.value.kind==case['expect']['kind']
        assert str(err.value).encode()==case['expect']['message'].encode()


@pytest.mark.parametrize(('exc','kind'),[(FileNotFoundError('HOST-SECRET'),'not_found'),
    (PermissionError('HOST-SECRET'),'denied'),(OSError(errno.EFBIG,'HOST-SECRET'),'invalid_input'),
    (OSError(errno.EIO,'HOST-SECRET'),'invalid_input')])
def test_primary_io_failures_are_typed_without_host_paths(exc,kind):
    class Reader:
        def read_raw(self,path):
            raise exc
    ctx=SimpleNamespace(path_policy=PathPolicy(),port=lambda name:Reader())
    with pytest.raises(AppError) as err:
        app.call('connections',{'path':'main.tscn'},ctx)
    assert err.value.kind==kind and 'HOST-SECRET' not in str(err.value)


def test_unknown_tool():
    with pytest.raises(AppError) as err:
        app.call('write_connections',{},None)
    assert err.value.kind=='unknown_tool'


def test_consumer_protocol_uses_existing_fs_shape():
    from ..ports import RawReader
    class Reader:
        def read_raw(self,path):
            return b''
    assert isinstance(Reader(),RawReader)


def test_include_code_reads_instances_and_reports_missing_script_sources():
    base = (b'[gd_scene format=3]\n'
            b'[ext_resource type="Script" path="res://receiver.gd" id="1"]\n'
            b'[node name="Base" type="Node"]\nscript = ExtResource("1")\n'
            b'[connection signal="changed" from="." to="." method="_on_changed"]\n')
    main = (b'[gd_scene format=3]\n'
            b'[ext_resource type="PackedScene" path="res://base.tscn" id="1"]\n'
            b'[node name="Assembly" type="Node"]\n'
            b'[node name="First" parent="." instance=ExtResource("1")]\n'
            b'[node name="Second" parent="." instance=ExtResource("1")]\n')
    missing = (b'[gd_scene format=3]\n'
               b'[ext_resource type="Script" path="res://gone.gd" id="1"]\n'
               b'[node name="Missing" type="Node"]\nscript = ExtResource("1")\n'
               b'[connection signal="changed" from="." to="." method="_on_changed"]\n')
    files = {'main.tscn': main, 'base.tscn': base, 'missing.tscn': missing,
             'receiver.gd': b'extends Node\nfunc _on_changed() -> void:\n    pass\n'}

    class Reader:
        def read_raw(self, path):
            try:
                return files[path]
            except KeyError:
                raise FileNotFoundError(path) from None

    ctx = SimpleNamespace(path_policy=PathPolicy(), port=lambda name: Reader())
    result = app.call('connections', {'path': 'main.tscn', 'include_code': True}, ctx)
    assert [row['to'] for row in result['analysis']['saved']] == ['Assembly/First', 'Assembly/Second']
    assert {'path': 'res://base.tscn', 'status': 'available'} in result['analysis']['sources']

    missing_result = app.call('connections', {'path': 'missing.tscn', 'include_code': True}, ctx)
    saved = missing_result['analysis']['saved'][0]
    assert saved['handler_status'] == 'unknown' and saved['confidence'] == 'uncertain'
    assert {'path': 'res://gone.gd', 'status': 'missing'} in missing_result['analysis']['sources']
