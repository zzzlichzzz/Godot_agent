"""GLB is a deterministic interchange artifact inside the existing file funnel."""
import json
import struct

import pytest

from python.modules.modeling.editor.app import ModelingCore
from python.formats import glb
from python.formats.png import encode as encode_png
from tests.py.integration.test_modeling_publication import publication
from tests.py.integration.test_modeling_workspace import invoke


def _chunks(raw):
    assert raw[:4] == b'glTF' and struct.unpack_from('<II', raw, 4) == (2, len(raw))
    offset = 12
    size, kind = struct.unpack_from('<I4s', raw, offset)
    assert kind == b'JSON'
    document = json.loads(raw[offset+8:offset+8+size].decode('utf-8').rstrip(' '))
    offset += 8 + size
    size, kind = struct.unpack_from('<I4s', raw, offset)
    assert kind == b'BIN\x00' and offset + 8 + size == len(raw)
    return document, raw[offset+8:]


def _animated_textured_spec():
    core = ModelingCore()
    document, _ = core.apply(core.new('arcade'), [
        {'op':'upgrade_schema','version':6},
        {'op':'add','id':'cabinet','type':'group','position':[1,0,0]},
        {'op':'add','id':'body','type':'box','parent':'cabinet','position':[0,1,0],
         'geometry':{'size':[1,2,.6]}},
        {'op':'pivot','id':'body','value':[0,-1,.3]},
        {'op':'add','id':'button','type':'cylinder','parent':'cabinet','position':[.1,2,.1],
         'geometry':{'radius':.04,'height':.03,'segments':12}},
        {'op':'material_texture','id':'default','texture':{
            'path':'res://art/panel.png','source':None,'filter':'nearest','repeat':True}},
        {'op':'animation_clip_set','clip':{
            'id':'button_press','name':'Button press','kind':'button_press',
            'duration_seconds':.2,'loop':False,'tracks':[{'element_id':'button','keys':[
                {'time':0,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]},
                {'time':.1,'translation_delta':[0,-.02,0],'rotation_delta':[0,0,0,1]},
                {'time':.2,'translation_delta':[0,0,0],'rotation_delta':[0,0,0,1]}]}]}},
    ], 'glb-fixture')
    return core, document, core.export_spec(document)


def test_glb_is_deterministic_embeds_sanitized_png_and_preserves_pivots_and_clips():
    core, source, spec = _animated_textured_spec()
    rgba = bytes([255, 20, 10, 255, 10, 20, 255, 255] * 2)
    png = encode_png(2, 2, rgba)
    before = core.serialize(source)

    first = glb.encode(spec, {'res://art/panel.png':png})
    assert first == glb.encode(spec, {'res://art/panel.png':png})
    assert before == core.serialize(source)
    document, binary = _chunks(first)
    assert document['asset']['version'] == '2.0'
    assert 'uri' not in document['buffers'][0]
    assert 'uri' not in document['images'][0]
    image_view = document['bufferViews'][document['images'][0]['bufferView']]
    image = binary[image_view['byteOffset']:image_view['byteOffset']+image_view['byteLength']]
    assert image == encode_png(2, 2, rgba)
    assert len(document['materials']) == 1
    assert document['materials'][0]['pbrMetallicRoughness']['baseColorTexture'] == {'index':0,'texCoord':0}
    assert document['textures'][0]['source'] == 0
    assert document['animations'][0]['extras']['gamodel_loop'] is False
    assert len(document['animations'][0]['channels']) == 2
    for source_mesh, exported in zip((row['mesh'] for row in spec['elements'] if row.get('mesh')),
                                     document['meshes']):
        accessor = document['accessors'][exported['primitives'][0]['indices']]
        view = document['bufferViews'][accessor['bufferView']]
        fmt = 'H' if accessor['componentType']==5123 else 'I'
        values = list(struct.unpack_from('<'+fmt*accessor['count'],binary,view['byteOffset']))
        source_indices = source_mesh['indices']
        assert values[:3] == [source_indices[0],source_indices[2],source_indices[1]]
    for animation in document['animations']:
        for sampler in animation['samplers']:
            for accessor_index in (sampler['input'],sampler['output']):
                view = document['bufferViews'][document['accessors'][accessor_index]['bufferView']]
                assert 'target' not in view
    nodes = {row.get('extras',{}).get('gamodel_id'):row for row in document['nodes']}
    body = nodes['body']
    content = document['nodes'][body['children'][0]]
    assert content['translation'] == [0, 1, -.3]
    assert document['scenes'][0]['nodes'] == [next(
        i for i,row in enumerate(document['nodes']) if row.get('extras',{}).get('gamodel_id')=='cabinet')]


def test_glb_rejects_missing_or_unreferenced_texture_bytes_and_output_over_budget():
    _, _, spec = _animated_textured_spec()
    with pytest.raises(ValueError):
        glb.encode(spec, {})
    with pytest.raises(ValueError):
        glb.encode(spec, {'res://art/panel.png':encode_png(1,1,b'\x00\x00\x00\xff'),
                          'res://art/extra.png':encode_png(1,1,b'\x00\x00\x00\xff')})
    with pytest.raises(ValueError):
        glb.encode(spec, {'res://art/panel.png':encode_png(1,1,b'\x00\x00\x00\xff')}, max_bytes=64)


def test_workspace_glb_and_referenced_png_share_one_preview_confirm_and_rollback(publication,tmp_path):
    agent, ports, identity = publication
    png = encode_png(2,2,bytes([20,80,160,255])*4)
    texture_path = tmp_path/'project/art/panel.png'
    texture_path.parent.mkdir()
    texture_path.write_bytes(png)
    invoke(agent,ports,action='batch',identity=identity,expected_revision=1,request_id='assign-texture',
        operations=[{'op':'material_texture','id':'default','texture':{
            'path':'res://art/panel.png','source':None,'filter':'nearest','repeat':True}}])
    prepare_args = dict(action='publish_prepare',identity=identity,expected_revision=2,
        request_id='glb-plan',path='res://models/cabinet.gamodel.json',include_glb=True)
    plan = invoke(agent,ports,**prepare_args)
    assert {row['path'] for row in plan['files']} == {
        'res://models/cabinet.gamodel.json','res://models/cabinet.tscn','res://models/cabinet.glb'}
    assert not (tmp_path/'project/models').exists()
    with ports['modeling_manual'].grant():
        reused = agent.call('modeling_workspace',dict(prepare_args,include_glb=False))
    assert not reused['ok'] and reused['kind']=='conflict'
    row = next(row for row in plan['files'] if row['path'].endswith('.glb'))
    page = invoke(agent,ports,action='publish_preview',identity=identity,plan_id=plan['plan_id'],
        digest=plan['digest'],path=row['path'],side='after',offset=0,limit=32768)
    raw = __import__('base64').b64decode(page['bytes_b64'])
    document, _ = _chunks(raw)
    assert document['images'] and document['meshes']
    assert not (tmp_path/'project/models').exists()
    committed = invoke(agent,ports,action='publish_confirm',identity=identity,expected_revision=2,
        request_id='glb-confirm',plan_id=plan['plan_id'],digest=plan['digest'],approved=True)
    assert committed['receipt']['state']=='COMMITTED'
    assert (tmp_path/'project/models/cabinet.glb').read_bytes()==raw
    rolled = invoke(agent,ports,action='publish_rollback',identity=identity,expected_revision=2,
        request_id='glb-rollback',plan_id=plan['plan_id'],digest=plan['digest'])
    assert rolled['receipt']['state']=='ROLLED_BACK'
    assert not (tmp_path/'project/models').exists()


def test_workspace_glb_requires_valid_referenced_png_before_preparing_wal(publication,tmp_path):
    agent, ports, identity = publication
    invoke(agent,ports,action='batch',identity=identity,expected_revision=1,request_id='missing-texture',
        operations=[{'op':'material_texture','id':'default','texture':{
            'path':'res://art/missing.png','source':None,'filter':'nearest','repeat':True}}])
    before = ports['journal'].plan_ids()
    with ports['modeling_manual'].grant():
        result = agent.call('modeling_workspace',dict(action='publish_prepare',identity=identity,
            expected_revision=2,request_id='missing-glb-texture',path='res://models/cabinet.gamodel.json',include_glb=True))
    assert not result['ok'] and result['kind'] in ('not_found','invalid_input')
    assert ports['journal'].plan_ids()==before
    assert not (tmp_path/'project/models').exists()
    invalid_png = tmp_path/'project/art/missing.png'
    invalid_png.parent.mkdir(parents=True)
    invalid_png.write_bytes(b'not a PNG')
    with ports['modeling_manual'].grant():
        invalid = agent.call('modeling_workspace',dict(action='publish_prepare',identity=identity,
            expected_revision=2,request_id='invalid-glb-texture',path='res://models/cabinet.gamodel.json',include_glb=True))
    assert not invalid['ok'] and invalid['kind']=='invalid_input'
    assert ports['journal'].plan_ids()==before
    assert not (tmp_path/'project/models').exists()


def test_glb_choice_is_preserved_for_view_only_recovery(publication,tmp_path):
    agent, ports, identity = publication
    texture_path = tmp_path/'project/art/panel.png'
    texture_path.parent.mkdir()
    texture_path.write_bytes(encode_png(1,1,b'\x10\x20\x30\xff'))
    invoke(agent,ports,action='batch',identity=identity,expected_revision=1,request_id='assign-recovery-texture',
        operations=[{'op':'material_texture','id':'default','texture':{
            'path':'res://art/panel.png','source':None,'filter':'linear','repeat':True}}])
    invoke(agent,ports,action='publish_prepare',identity=identity,expected_revision=2,
        request_id='recovery-glb-plan',path='res://models/cabinet.gamodel.json',include_glb=True)
    current = invoke(agent,ports,action='reopen',identity=identity,expected_revision=2,
        request_id='reopen-glb-plan')['identity']
    record = invoke(agent,ports,action='publish_list',identity=current)['items'][0]
    assert record['state']=='PREPARED' and not record['confirmation_available']
    assert record['reprepare']['include_glb'] is True
