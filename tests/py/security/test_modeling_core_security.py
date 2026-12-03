"""No public authority or game effects from the internal modeling data core."""
from copy import deepcopy
import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore


@pytest.mark.parametrize('changes', [dict(position=[1,0,0]), dict(basis=[2,0,0,0,1,0,0,0,1])])
def test_set_parent_transform_cannot_bypass_locked_descendant(changes):
    core = ModelingCore()
    document, _ = core.apply(core.new('m'), [dict(op='add',id='g',type='group'),
        dict(op='add',id='b',type='box',parent='g',locked=True)], 'initial')
    before = deepcopy(document)
    with pytest.raises(AppError) as error:
        core.apply(document, [dict(op='set',id='g',changes=changes)], 'bypass')
    assert error.value.kind == 'denied'
    assert document == before


@pytest.mark.parametrize('field', ['script','url','class','path','confirmed','allow_all'])
def test_untrusted_model_fields_never_become_code_paths_or_consent(field):
    core = ModelingCore()
    document = core.new('m')
    operation = dict(op='add',type='box',id='b')
    operation[field] = 'untrusted data'
    with pytest.raises(AppError):
        core.apply(document, [operation], 'injection')
    assert document['elements'] == []


@pytest.mark.parametrize('id', ['../foreign','res://x','C:\\x','https://invalid.example','a/b'])
def test_ids_cannot_be_interpreted_as_paths(id):
    core = ModelingCore()
    with pytest.raises(AppError) as error:
        core.apply(core.new('m'), [dict(op='add',type='box',id=id)], 'paths')
    assert error.value.kind == 'invalid_input'
