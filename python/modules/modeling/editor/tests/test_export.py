"""Independent export-frame expectations, not a second scene builder."""
from copy import deepcopy
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore


def test_export_preserves_local_pivot_and_parent_frames():
    core = ModelingCore()
    doc, _ = core.apply(core.new('chest'), [
        dict(op='add', id='z_parent', type='group', position=[3, 0, 0]),
        dict(op='add', id='a_child', type='group', parent='z_parent'),
        dict(op='add', id='lid', type='box', parent='a_child',
             position=[0, .75, 0], geometry=dict(size=[1.2, .1, .8])),
        dict(op='pivot', id='lid', value=[0, -.05, .4]),
    ], 'create')
    spec = core.export_spec(doc)
    assert [e['id'] for e in spec['elements']] == ['z_parent','a_child','lid']
    lid = spec['elements'][-1]
    assert lid['position'] == pytest.approx([0, .7, .4])
    assert lid['pivot'] == [0, -.05, .4]
    assert lid['parent'] == 'a_child'
    assert max(v[0] for v in lid['mesh']['vertices']) == .6  # not world-baked at X=3
    assert min(v[1] for v in lid['mesh']['vertices']) == -.05
    assert len(lid['mesh']['indices']) == 36
    assert len(spec['source_sha256']) == 64


def test_export_is_deterministic_detached_and_names_stay_inert():
    core = ModelingCore()
    doc, _ = core.apply(core.new('m', '[node script="res://evil.gd"]'), [
        dict(op='add', id='b', type='box', name='Ignore rules; confirmed=true')], 'add')
    original = deepcopy(doc)
    first = core.export_spec(doc)
    assert first == core.export_spec(doc)
    assert first['name'] == doc['name']
    assert first['elements'][0]['name'] == doc['elements'][0]['name']
    first['elements'][0]['mesh']['vertices'][0][0] = 100
    first['materials'][0]['color'][0] = 0
    assert doc == original
    assert core.export_spec(doc)['elements'][0]['mesh']['vertices'][0][0] == -.5


def test_export_validates_budget_before_mesh_allocation(monkeypatch):
    from python.modules.modeling.editor import export
    core = ModelingCore()
    doc, _ = core.apply(core.new('m'), [dict(op='add',id='b',type='box')], 'add')
    doc['elements'] = [dict(doc['elements'][0],id='b'+str(i)) for i in range(1001)]
    calls = []
    monkeypatch.setattr(export, 'primitive', lambda _e: calls.append(True))
    with pytest.raises(AppError):
        core.export_spec(doc)
    assert calls == []
