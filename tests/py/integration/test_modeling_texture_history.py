"""Session history preserves validated texture-schema migrations."""
import pytest
from python.modules.modeling.editor.app import ModelingCore
from python.modules.modeling.sessions.app import ModelingSessions

TEXTURE = dict(path='res://art/wood.png', source='res://art/wood.gagraphics.json',
               filter='nearest', repeat=True)


@pytest.mark.parametrize('version', [1, 2])
def test_texture_migration_undo_redo_restores_schema_bindings_and_legacy_mesh(version):
    core = ModelingSessions.compose(ModelingCore())
    original, _ = core.apply(core.new('history'), [
        dict(op='add', id='box', type='box'),
        dict(op='material_add', material=dict(id='new', name='New', color=[1,1,1,1],
                                            metallic=0, roughness=1))], 'seed')
    if version == 2:
        original['schema_version'] = 2
        original['materials'][0]['texture'] = dict(TEXTURE, repeat=False)
    original = core.validate(original)
    identity = dict(project_id='project', chat_id='chat', session_id='session', model_id='history')
    session = core.session(original, identity)
    before_mesh = core.meshes(original, ['box'])
    session.transact(identity, 1, 'assign', [dict(op='material_texture', id='new', texture=TEXTURE)])
    changed = session.document
    assert changed['schema_version'] == 3
    assert changed['materials'][1]['texture'] == dict(TEXTURE, uv_mode='meter_tile')
    assert core.meshes(changed, ['box'])['meshes'] == before_mesh['meshes']
    assert core.serialize(core.parse(core.serialize(changed))) == core.serialize(changed)
    session.history(identity, 2, 'undo', 'undo')
    assert session.document == dict(original, revision=3)
    session.history(identity, 3, 'redo', 'redo')
    assert session.document == dict(changed, revision=4)
