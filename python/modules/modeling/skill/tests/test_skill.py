from python.modules.modeling.skill.app import call
from python.modules.modeling.skill.service import build_skill
from python.kernel.errors import AppError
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
    assert 'Save/export is separately confirmed.' in rules
    assert 'never force overwrite or auto-merge' in skill.load(['feedback'])['text']


def test_feedback_explains_advisory_surface_conflicts_and_incomplete_analysis():
    feedback=build_skill(None).load(['feedback'])['text']
    assert 'coplanar_surface_overlap' in feedback and 'repair_applied=false' in feedback
    assert 'not a camera/depth or moving-part safety guarantee' in feedback
    assert 'surface_analysis_incomplete' in feedback and 'never claim a complete scan' in feedback
    assert 'Do not invent hidden names or geometry' in feedback
