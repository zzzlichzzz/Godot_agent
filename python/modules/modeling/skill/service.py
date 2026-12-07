"""Progressively loaded provider skill; it never executes project data."""
from python.kernel.errors import AppError
from .content import SECTIONS


class ModelingSkill:
    skill_id = 'godot-modeling'
    version = '1.7.1'

    _sections = SECTIONS

    def discover(self):
        return dict(skill_id=self.skill_id, version=self.version,
                    purpose='AI-first editable indexed-mesh assets in an isolated, consent-bound draft.',
                    dependencies=['modeling.editor', 'modeling.workspace'],
                    availability='editor', sections=sorted(self._sections),
                    load=dict(tool='modeling_skill',command='load',sections=['rules','schema']),
                    mcp_load=dict(tool='modeling_skill',command='load',sections=['rules','schema','mcp','limits']),
                    mcp_note='MCP callers: run mcp_load alone and inspect its result before other calls. '
                             'modeling_workspace is manual-only; do not probe it, even alongside skill loading.')

    def load(self, sections):
        if not isinstance(sections, list) or not 1 <= len(sections) <= 4:
            raise AppError('invalid_input', 'Нужен непустой список разделов навыка (1–4).')
        if any(not isinstance(item, str) or item not in self._sections for item in sections):
            raise AppError('not_found', 'Запрошен неизвестный раздел modeling skill.')
        text = '\n'.join('## '+item+'\n'+self._sections[item] for item in sections)
        if len(text.encode('utf-8')) > 16000:
            raise AppError('unavailable', 'Разделы навыка превышают лимит контекста.')
        return dict(skill_id=self.skill_id, version=self.version, sections=list(sections), text=text)


def build_skill(_fs):
    return ModelingSkill()
