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


def test_guidance_addresses_the_actual_mcp_connection_resource_shape():
    tools = call(dict(command='load', section='tools'))['content']
    for criterion in ('resource.scope.context.identity', 'resource.scope.draft_id',
                      'resource.consent', 'resource.remaining_commands',
                      'No scope means no authority'):
        assert criterion in tools


def test_guidance_does_not_wrap_the_decoded_connection_resource():
    tools = call(dict(command='load', section='tools'))['content']
    for criterion in ('decoded JSON object itself is the resource', 'no outer resource key',
                      'resource.scope.context.width', 'resource.scope.context.height',
                      'resource.scope.context.revision'):
        assert criterion in tools


def test_guidance_names_the_server_offer_result_not_a_local_driver_status():
    workflow = call(dict(command='load', section='workflow'))['content']
    for criterion in ("status:'accepted'", 'applied:true', 'working_revision',
                      "'offered' is not the server status", 'not artistic approval'):
        assert criterion in workflow


def test_known_applied_offer_is_not_replayed_after_local_validation_failure():
    review = call(dict(command='load', section='review'))['content']
    for criterion in ('saved accepted/applied response', 'local validation fails',
                      'do not resend', 'Do not fabricate', 'separate native publication'):
        assert criterion in review


def test_guidance_states_existing_plan_bounds_without_new_authority():
    workflow = call(dict(command='load', section='workflow'))['content']
    for criterion in ('brief is at most 160 characters', '1-16 roles',
                      'top_left|top_right|front|none', 'No extra plan fields'):
        assert criterion in workflow


def test_guidance_documents_optional_native_preview_metadata():
    review = call(dict(command='load', section='review'))['content']
    for criterion in ('Missing image_scale means 1', 'missing image_rect means tile',
                      'do not replay a successful command'):
        assert criterion in review


def test_reference_conversion_distinguishes_input_roles_and_read_authority():
    review = call(dict(command='load', section='review'))['content']
    for criterion in ('original defines geometry, pose and expression',
                      'style target defines pixel style', 'sampled/quantized',
                      'does not authorize reading or sharing other files'):
        assert criterion in review


def test_guidance_distinguishes_checkerboard_presentation_from_transparent_art():
    review = call(dict(command='load', section='review'))['content']
    for criterion in ("background:'checkerboard'", 'image_background', 'not an artwork layer',
                      'raw transparent preview', 'palette, indices and mask stay unchanged'):
        assert criterion in review


@pytest.mark.parametrize('args', [dict(command='approve'), dict(command='load', section='unknown'),
                                 dict(command='discover', approved=True)])
def test_guidance_cannot_be_used_to_approve_or_expand_drawing_scope(args):
    with pytest.raises(AppError):
        call(args)
