"""Stable interpreter-only presentation; never normalize business observations."""
import ast
from copy import deepcopy


def ast_dump(value):
    """Match the pinned empty-list display without changing the observed AST."""
    if not isinstance(value, ast.AST):
        raise TypeError('expected an AST node')
    clone = deepcopy(value)
    for node in ast.walk(clone):
        node._fields = tuple(name for name in node._fields
                             if not (isinstance(getattr(node, name, None), list)
                                     and not getattr(node, name)))
    return ast.dump(clone, include_attributes=True)


def exception_message(error):
    """Canonicalize only the exact built-in None-membership TypeError wording."""
    if (type(error) is TypeError and
            error.args == ("argument of type 'NoneType' is not iterable",)):
        return "argument of type 'NoneType' is not a container or iterable"
    return str(error)
