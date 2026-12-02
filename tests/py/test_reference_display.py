"""Interpreter display compatibility must not erase semantic or location changes."""
import ast
from copy import deepcopy

import pytest

from tests.py.reference_display import ast_dump, exception_message


@pytest.mark.parametrize('source', [
    'f()', 'def f():\n    pass\n', '[]', '[1]',
    'f(0, named=False)', 'class A:\n    pass\n',
])
def test_ast_display_is_repeatable_and_never_mutates_observed_nodes(source):
    tree = ast.parse(source)
    original = ast.dump(tree, include_attributes=True)
    fields = [(node, node._fields) for node in ast.walk(tree)]
    rendered = ast_dump(tree)
    assert ast_dump(tree) == rendered
    assert ast.dump(tree, include_attributes=True) == original
    assert all(node._fields == before for node, before in fields)


def test_only_empty_list_fields_are_omitted():
    node = ast.Call(func=ast.Name(id='f', ctx=ast.Load()), args=[], keywords=[])
    node.lineno, node.col_offset = 7, 3
    assert ast_dump(node) == "Call(func=Name(id='f', ctx=Load()), lineno=7, col_offset=3)"
    assert node.args == [] and node.keywords == []
    assert 'args' in node._fields and 'keywords' in node._fields


@pytest.mark.parametrize('value', [None, False, 0, ''])
def test_nonlist_values_remain_distinguishable(value):
    assert ast_dump(ast.Constant(value=value)) == 'Constant(value=%r)' % value


@pytest.mark.parametrize('mutation', ['name', 'value', 'argument_order', 'location', 'statement'])
def test_significant_ast_changes_still_fail_comparison(mutation):
    original = ast.parse('f(1, 2)\n')
    changed = deepcopy(original)
    call = changed.body[0].value
    if mutation == 'name':
        call.func.id = 'other'
    elif mutation == 'value':
        call.args[0].value = False
    elif mutation == 'argument_order':
        call.args.reverse()
    elif mutation == 'location':
        ast.increment_lineno(changed, 1)
    else:
        changed.body.append(ast.Pass())
    assert ast_dump(changed) != ast_dump(original)


def test_empty_display_does_not_accept_non_ast_values():
    with pytest.raises(TypeError, match='AST'):
        ast_dump([])


OLD = "argument of type 'NoneType' is not iterable"
PINNED = "argument of type 'NoneType' is not a container or iterable"


def test_only_exact_builtin_membership_typeerror_is_canonicalized():
    assert exception_message(TypeError(OLD)) == PINNED
    assert exception_message(TypeError(PINNED)) == PINNED
    with pytest.raises(TypeError) as failure:
        'item' in None
    assert exception_message(failure.value) == PINNED


class CustomTypeError(TypeError):
    pass


@pytest.mark.parametrize('error', [
    ValueError(OLD), RuntimeError(OLD), CustomTypeError(OLD),
    TypeError(OLD + '.'), TypeError(OLD, 'other'),
    TypeError("argument of type 'int' is not iterable"),
])
def test_other_exception_types_arguments_and_messages_stay_exact(error):
    assert exception_message(error) == str(error)


def test_observation_boundaries_preserve_ordinary_values(tmp_path):
    from tests.py.judge_a1.observations import normalize as a1_normalize
    from tests.py.transfer_t1.observations import normalize as t1_normalize
    assert a1_normalize(OLD, tmp_path) == OLD
    assert a1_normalize(TypeError(OLD), tmp_path) == {'error': 'TypeError', 'message': PINNED}
    assert a1_normalize(ValueError(OLD), tmp_path) == {'error': 'ValueError', 'message': OLD}
    observed = {'count': 0, 'enabled': False, 'items': [], 'text': OLD}
    assert a1_normalize(observed, tmp_path) == observed
    assert t1_normalize(observed, tmp_path) == observed
    tree = ast.parse('f()')
    assert t1_normalize(tree, tmp_path) == {'AST': ast_dump(tree)}
