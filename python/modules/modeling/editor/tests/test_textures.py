"""Explicit v1 -> v2 texture upgrade, bounded native paths and UV seams."""
import copy
import pytest
from python.kernel.errors import AppError
from python.modules.modeling.editor.domain.document import new_document, validate
from python.modules.modeling.editor.domain.operations import apply_batch
from python.modules.modeling.editor.domain.mesh import primitive
from python.modules.modeling.editor.domain.query import read

TEXTURE = dict(path='res://art/wood.png', source='res://art/wood.gagraphics.json', filter='nearest', repeat=True)


def test_material_query_exposes_detached_texture_and_preserves_v1_default_fields():
    original = new_document('model')
    assert 'texture' not in read(original, view='materials')['items'][0]
    assert read(original, view='materials', fields=['id', 'texture'])['items'] == [dict(id='default', texture=None)]
    changed, _ = apply_batch(original, [dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    rows = read(changed, view='materials')['items']
    assert rows[0]['texture'] == TEXTURE
    rows[0]['texture']['path'] = 'res://other.png'
    assert changed['materials'][0]['texture'] == TEXTURE
    assert read(changed, view='materials', fields=['texture'])['items'] == [dict(texture=TEXTURE)]


def test_explicit_texture_upgrade_retains_old_source_and_materials():
    original = new_document('model')
    changed, _ = apply_batch(original, [dict(op='material_texture', id='default', texture=TEXTURE)], 'texture')
    assert original['schema_version'] == 1 and 'texture' not in original['materials'][0]
    assert changed['schema_version'] == 2 and changed['materials'][0]['texture'] == TEXTURE
    assert validate(changed) == changed
    forged = copy.deepcopy(original); forged['materials'][0]['texture'] = TEXTURE
    with pytest.raises(AppError): validate(forged)
    for path in ('../wood.png', 'res://../wood.png', 'https://host/x.png', 'res://addons/../x.png', 'res://x.gd'):
        bad = dict(TEXTURE, path=path)
        with pytest.raises(AppError): apply_batch(original, [dict(op='material_texture', id='default', texture=bad)], 'bad')


@pytest.mark.parametrize('kind,geometry', [('box', dict(size=[1,1,1])), ('cylinder', dict(radius=1, height=2, segments=8))])
def test_uvs_cover_every_vertex_and_preserve_cylinder_seam(kind, geometry):
    mesh = primitive(dict(type=kind, geometry=geometry))
    assert len(mesh['uvs']) == len(mesh['vertices']) == len(mesh['normals'])
    assert all(len(uv) == 2 and all(0 <= v <= 1 for v in uv) for uv in mesh['uvs'])
    assert {uv[0] for uv in mesh['uvs']} >= {0, 1}
    if kind == 'cylinder':
        assert mesh['uvs'][0] == [0, 1] and mesh['uvs'][29] == [1, 1]
