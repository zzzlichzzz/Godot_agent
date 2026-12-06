"""Real inspector controls, no provider/MCP; needs a freshly built source-v4 EXE."""
from hashlib import sha256
import struct
import zlib

import pytest

from python.modules.modeling.editor.app import ModelingCore
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


def fixture_png():
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    # Asymmetric four-colour tile makes flips/turns visible; no image dependencies.
    pixels = b'\x00\xff\x00\x00\xff\x00\xff\x00\xff\x00\x00\x00\xff\xff\xff\xff\x00\xff'
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',2,2,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(pixels))+chunk(b'IEND',b''))


@pytest.mark.needs_live
def test_native_saved_per_face_uv_mapping_explicit_migration_history_and_export(tmp_path):
    project = tmp_path/'project'
    project.mkdir()
    png = fixture_png()
    (project/'tile.png').write_bytes(png)
    core = ModelingCore()
    document, _ = core.apply(core.new('uv_fixture'),[
        dict(op='add',id='part',type='box',geometry=dict(size=[2,1,.5])),
        dict(op='add',id='cylinder',type='cylinder',position=[3,0,0],
             geometry=dict(radius=.5,height=2,segments=8)),
        dict(op='material_add',material=dict(id='other',name='Unchanged',color=[1,1,1,1],metallic=0,roughness=1)),
        dict(op='add',id='private',type='box',material='other',position=[-3,0,0]),
    ],'seed')
    document['schema_version'] = 2
    for material in document['materials']:
        material['texture'] = dict(path='res://tile.png',source=None,filter='nearest',repeat=False)
    source = core.serialize(document)
    (project/'legacy.gamodel.json').write_bytes(source)
    run_native_roundtrip(tmp_path,'uv_mapping','MODELING_NATIVE_UV_MAPPING_OK',editor_plugin=True)
    assert sha256((project/'tile.png').read_bytes()).digest() == sha256(png).digest()
    assert (project/'legacy.gamodel.json').read_bytes() == source
    saved = core.parse((project/'saved.gamodel.json').read_bytes())
    assert saved['schema_version'] == 4
    materials = {m['id']:m for m in saved['materials']}
    assert materials['default']['texture']['uv_faces'] == {
        'front/-Z':dict(rotation=90,flip_u=True,flip_v=False,tile_m=[.25,2]),
        'side/2':dict(rotation=180,flip_u=False,flip_v=True,tile_m=[1,.5]),
        'top/+Y':dict(rotation=270,flip_u=False,flip_v=False,tile_m=[1,1]),
    }
    assert materials['other']['texture'] == dict(document['materials'][1]['texture'],uv_mode='legacy',uv_faces={})
