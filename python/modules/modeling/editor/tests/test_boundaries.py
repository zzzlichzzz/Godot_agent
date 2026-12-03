"""Malformed JSON-shaped values and capacity checks precede publication/allocation."""
from copy import deepcopy
import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.domain import document, mutation
from python.modules.modeling.editor.domain.document import new_document, validate
from python.modules.modeling.editor.domain.operations import apply_batch


def model():
    return apply_batch(new_document('m'), [dict(op='add', id='box', type='box')], 'add')[0]


@pytest.mark.parametrize('field', ['type','material','parent','id','name','order','position','basis','pivot','geometry','visible','locked'])
@pytest.mark.parametrize('value', [None, [], {}, True, 1, 'bad'])
def test_malformed_element_fields_fail_with_typed_errors(field, value):
    doc = model()
    doc['elements'][0][field] = value
    # Some replacements are deliberately valid; invalid data must never leak native exceptions.
    try:
        validate(doc)
    except AppError as error:
        assert error.kind == 'invalid_input' and error.hint


@pytest.mark.parametrize('op', [dict(op='set', id=[], changes={}), dict(op='group', ids=['box'], parent={}),
    dict(op='add', type='box', material={}), dict(op='delete', ids=[{}]),
    dict(op='set', id='box', changes=dict(material=[]))])
def test_unhashable_operation_data_is_typed_and_atomic(op):
    doc = model()
    before = deepcopy(doc)
    with pytest.raises(AppError): apply_batch(doc, [op], 'invalid')
    assert doc == before


def test_repeat_preflights_total_capacity_before_cloning(monkeypatch):
    doc = model()
    doc, _ = apply_batch(doc, [dict(op='add', id='second', type='box')], 'second')
    def forbidden(*_args, **_kwargs): raise AssertionError('clone ran before preflight')
    monkeypatch.setattr(mutation.Mutation, 'clone', forbidden)
    with pytest.raises(AppError):
        apply_batch(doc, [dict(op='repeat', ids=['box','second'], count=999, step=[1,0,0], space='world')], 'repeat')


def test_triangle_budget_preflights_repeat_before_mesh_or_copy(monkeypatch):
    doc, _ = apply_batch(new_document('m'), [dict(op='add', id='c', type='cylinder',
                       geometry=dict(radius=1,height=1,segments=128))], 'c')
    def forbidden(*_args, **_kwargs): raise AssertionError('clone ran before triangle preflight')
    monkeypatch.setattr(mutation.Mutation, 'clone', forbidden)
    with pytest.raises(AppError):
        apply_batch(doc, [dict(op='repeat', ids=['c'], count=196, step=[1,0,0], space='world')], 'repeat')


def test_geometry_coordinates_not_just_transform_obey_finite_budget():
    with pytest.raises(AppError):
        apply_batch(new_document('m'), [dict(op='add', type='box', position=[1e6,0,0],
                    geometry=dict(size=[2,2,2]))], 'oversize')


def test_batch_limit_before_mutation(monkeypatch):
    def forbidden(*_args, **_kwargs): raise AssertionError('allocated mutation context')
    monkeypatch.setattr(mutation.Mutation, '__init__', forbidden)
    with pytest.raises(AppError):
        apply_batch(new_document('m'), [dict(op='rename',name='x')]*257, 'oversize')
