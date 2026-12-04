"""Drawing guidance stays shared/read-only and explicitly covers character alpha."""
import pytest

from python.kernel.errors import AppError
from python.modules.graphics.editor.skill import call


def test_shared_skill_keeps_three_stage_guides_and_character_transparency():
    discovered = call(dict(command='discover'))
    assert discovered['sections'] == ['workflow', 'tools', 'review']
    assert discovered['tool'] == 'graphics_ai'
    workflow = call(dict(command='load', section='workflow'))['content']
    review = call(dict(command='load', section='review'))['content']
    assert 'For game characters use a transparent background' in workflow
    assert 'untouched pixels stay transparent' in workflow
    for criterion in ('negative space', 'native size', 'connected clusters', 'pillow shading',
                      'outside the character transparent', 'must not enter the PNG',
                      'draft_back to the silhouette', 'NOT a visual-quality verdict'):
        assert criterion in review
    assert not {'identity', 'draft_id', 'approval', 'approved'} & discovered.keys()


def test_reference_guidance_respects_fixed_resolution_and_crisp_pixel_review():
    review = call(dict(command='load', section='review'))['content']
    for criterion in ('Respect the requested canvas', '32x32', 'never silently increase',
                      'eye spacing', 'view:', 'scale:', 'nearest-neighbor'):
        assert criterion in review


@pytest.mark.parametrize('args', [dict(command='approve'), dict(command='load', section='unknown'),
                                 dict(command='discover', approved=True)])
def test_guidance_cannot_be_used_to_approve_or_expand_drawing_scope(args):
    with pytest.raises(AppError):
        call(args)
