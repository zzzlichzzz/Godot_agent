from python.modules.modeling.skill.app import call
from python.modules.modeling.skill.service import build_skill
from python.kernel.errors import AppError
import json
import pytest


def test_discovery_is_compact_and_sections_are_progressive():
    skill=build_skill(None)
    short=skill.discover()
    assert len(str(short))<2000 and short['skill_id']=='godot-modeling'
    assert 'operations' not in short
    assert 'rules' in short['sections']
    assert '## schema' not in skill.load(['rules'])['text']
    assert 'column-major' in skill.load(['schema'])['text']
    with pytest.raises(AppError):skill.load(['not-installed'])


def test_skill_factory_does_not_need_project_or_editor():
    class Context:
        def port(self,name):
            assert name=='modeling_skill'
            return build_skill(None)
    assert call('modeling_skill',dict(command='discover'),Context())['availability']=='editor'


def test_rules_require_autonomous_work_without_repeated_permission_questions():
    skill=build_skill(None)
    rules=skill.load(['rules'])['text']
    assert 'Act autonomously within the approved draft scope.' in rules
    assert 'Do not ask for repeated permission to create parts, edit geometry or revise your draft.' in rules
    assert 'Ask only when a material ambiguity blocks the task or the requested action needs a new scope.' in rules
    assert 'Identity, draft_id, fields and IDs are consent-bound' in rules
    assert 'Save/export requires separate native file permission' in rules
    assert 'draft scope never grants it' in rules
    assert 'never force overwrite or auto-merge' in skill.load(['feedback'])['text']


def test_feedback_explains_advisory_surface_conflicts_and_incomplete_analysis():
    feedback=build_skill(None).load(['feedback'])['text']
    assert 'Equal element_id/other_element_id' in feedback and 'face layers inside one mesh' in feedback
    assert 'separate those layers or remove hidden overlaps' in feedback
    assert 'coplanar_surface_overlap' in feedback and 'repair_applied=false' in feedback
    assert 'not a camera/depth or moving-part safety guarantee' in feedback
    assert 'surface_analysis_incomplete' in feedback and 'never claim a complete scan' in feedback
    assert 'Do not invent hidden names or geometry' in feedback


def test_usability_guidance_names_spaces_hinge_and_real_capability_boundaries():
    text=build_skill(None).load(['rules','schema','feedback','limits'])['text']
    assert len(text.encode('utf-8')) <= 16000
    for phrase in ('face_space=element','coordinate_space=world','front/-Z',
                   'element-local','center is world-space only','do not mix local/world',
                   'AI draft |','Native/manual |','Unavailable |','Narrow hinge read:'):
        assert phrase in text
    assert 'PNG alpha alone does not enable blending' in text
    assert 'not a safe-gap recommendation' in text
    assert 'affected_ids lists directly changed element records' in text
    assert 'descendants even when their IDs are absent' in text


def test_group_hinge_and_native_publication_handoff_are_explicit():
    feedback=build_skill(None).load(['feedback'])['text']
    assert 'Keep the lid as a separate mesh assembly' in feedback
    assert 'panel and trim are children of a group with its own hinge pivot' in feedback
    assert 'Hinge open preview:' in feedback and 'Hinge close preview:' in feedback
    assert 'do not create or save an animation clip' in feedback
    assert 'Use animation_clip_set after explicit schema-6 upgrade' in feedback
    assert 'Hinge clip:' in feedback and 'rotation_delta' in feedback
    for phrase in ('world-axis-aligned bounds','Модель → Сохранить / экспорт…','Экспорт GLB…',
                   '.gamodel.json','.tscn','Файлы без подтверждений',
                   'before draft_offer','enabled by default','bounded GLB summary',
                   'valid PNGs referenced by materials are embedded'):
        assert phrase in feedback


def test_per_face_uv_controls_are_manual_not_invented_ai_or_path_authority():
    skill=build_skill(None)
    text=skill.load(['rules','feedback'])['text']
    for phrase in ('loading never remaps','manual native handoff','copies PNG/UV',
                   '0/90/180/270','metres per tile','Legacy UV stays unchanged',
                   'explicit Перевести этот материал','undoable'):
        assert phrase in text
    assert 'material_uv' not in skill.load(['schema'])['text']


def test_editable_polygon_contract_is_bounded_authored_and_keeps_unsupported_tools_explicit():
    skill = build_skill(None)
    text = skill.load(['rules', 'schema', 'feedback', 'limits'])['text']
    for phrase in ('upgrade_schema', 'version:5', 'schema 6', 'uv_islands', 'mesh_vertex_set',
                   'mesh_corner_uv_set', 'component:"vertices"|"faces"|"corners"',
                    'without holes', 'authored per corner', '<=8192 total face corners',
                      'mesh_extrude:', 'mesh_inset:', 'mesh_bevel:', 'mesh_bridge:', 'mesh_split:',
                    'animation_clip_set:', 'No PNG/path/publication'):
        assert phrase in text
    assert 'Only box/cylinder/group' not in text


def test_asset_intent_is_mesh_first_bounded_and_does_not_fake_missing_deliverables():
    skill=build_skill(None)
    text=skill.load(['schema','feedback'])['text']
    for phrase in ('asset_intent','triangle_budget','representation:"indexed_mesh"',
                   'indexed_mesh mode refuses primitives','No file paths, images',
                   'Textures still block draft_offer', 'animation goals require matching authored clips',
                    'mesh_bevel:', 'mesh_bridge:', 'mesh_split:', 'There is no automatic unwrap'):
        assert phrase in text
    assert skill.version=='1.8.3'


def test_mcp_discovery_routes_to_ai_resource_not_manual_authority():
    skill=build_skill(None)
    discovery=skill.discover()
    assert discovery['mcp_load']==dict(tool='modeling_skill',command='load',
                                      sections=['rules','schema','mcp','limits'])
    text=skill.load(discovery['mcp_load']['sections'])['text']
    assert len(text.encode('utf-8'))<=16000
    for phrase in ('godot-agent://modeling/connection', 'modeling_workspace is manual-only',
                   'resources/read', 'Do not emit agent_action', 'Never read connection.json',
                   'Prepare operations before reading scope', 'same tool-execution call',
                   'remaining_seconds', 'expires_at', 'new draft_id is a new attempt',
                   'Do not offer an unfinished draft'):
        assert phrase in text


def test_mcp_discovery_and_tool_metadata_require_reading_guidance_first():
    from python.modules.modeling.skill.tools import TOOLS
    discovery=build_skill(None).discover()
    assert 'mcp_load alone' in discovery['mcp_note']
    assert 'inspect its result before other calls' in discovery['mcp_note']
    assert 'do not probe it' in discovery['mcp_note']
    assert 'load section mcp alone before editing' in TOOLS[0].description


def test_mcp_continuation_requires_native_pins_and_existing_revision():
    text=build_skill(None).load(['mcp'])['text']
    for phrase in ('Only scope.continuation', 'separate native decision',
                   'scope.continuation.revision', 'not draft_create',
                   'Do not assume variables persist'):
        assert phrase in text


def test_mcp_transport_budget_is_explicit_and_does_not_confuse_source_with_wire_size():
    skill=build_skill(None)
    text=skill.load(skill.discover()['mcp_load']['sections'])['text']
    assert len(text.encode('utf-8'))<=16000
    budget=json.loads(next(line.removeprefix('Batch limits JSON: ')
        for line in text.splitlines() if line.startswith('Batch limits JSON: ')))
    assert budget==dict(max_line_bytes=8388608,target_arguments_bytes=7500000,
                        max_json_nodes=650000,max_operations=256)
    for phrase in ('TextEncoder', 'JSON.stringify(arguments)', 'not string.length',
                   'not the 8MiB source limit', 'complete operations in dependency order',
                    'single operation', 'never truncate', '650000 JSON nodes',
                   'Stay within byte, node, operation and consent limits'):
        assert phrase in text


def test_mcp_batches_require_receipts_and_unknown_timeout_outcomes_are_read_before_retry():
    text=build_skill(None).load(['mcp'])['text']
    for phrase in ('Measure before dispatch', 'returned draft revision',
                   'inspect every receipt before sending the next chunk',
                   'read the saved revision before retrying', 'Timeout does not prove failure or success',
                   'fresh approved continuation of the same draft', 'never offer an incomplete asset'):
        assert phrase in text


@pytest.mark.parametrize('sections', [
    ['rules','schema','feedback','limits'], ['rules','schema','mcp','limits']])
def test_default_guidance_distinguishes_object_axes_from_readable_outside_axes(sections):
    text = build_skill(None).load(sections)['text']
    assert len(text.encode('utf-8')) <= 16000
    for phrase in ('+X object-right', 'load orientation',
                   'readable-right=up.cross(outward-normal)', 'front/-Z reads toward -X'):
        assert phrase in text


def test_orientation_section_defines_outside_frames_and_asymmetric_clockwise_example():
    skill = build_skill(None)
    assert 'orientation' in skill.discover()['sections']
    text = skill.load(['orientation'])['text']
    frames = json.loads(next(line.removeprefix('Readable frames JSON: ')
        for line in text.splitlines() if line.startswith('Readable frames JSON: ')))
    assert frames == {
        'front':{'normal':[0,0,-1],'right':[-1,0,0],'up':[0,1,0]},
        'back':{'normal':[0,0,1],'right':[1,0,0],'up':[0,1,0]},
        'left':{'normal':[-1,0,0],'right':[0,0,1],'up':[0,1,0]},
        'right':{'normal':[1,0,0],'right':[0,0,-1],'up':[0,1,0]}}
    marker = json.loads(next(line.removeprefix('Asymmetric marker JSON: ')
        for line in text.splitlines() if line.startswith('Asymmetric marker JSON: ')))
    points = marker['outline']
    assert marker['width'] == .7 and marker['height'] == 1
    # Independent signed area: clockwise as seen outside, not a mirrored F.
    assert sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(points,points[1:]+points[:1])) < 0
    assert points == [[0,0],[0,1],[.7,1],[.7,.8],[.2,.8],
                      [.2,.6],[.6,.6],[.6,.4],[.2,.4],[.2,0]]
    for phrase in ('unit outward normal n', 'r=normalize(up_hint.cross(n))',
                   'u=n.cross(r)', 'origin+r*s+u*t', 'both glyph outlines and glyph advances',
                   'PNG UV=[s/width,1-t/height]', 'reverse corner order',
                   'keeping each UV attached', 'composed parent transform',
                   'Never globally flip', 'not an automatic unwrap',
                   'does not grant texture assignment', 'does not prove visual correspondence'):
        assert phrase in text
