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
