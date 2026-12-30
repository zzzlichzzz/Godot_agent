"""Read-only refactor proposals shared by the judge and the write scenario."""
from base64 import b64decode

from python.kernel.errors import AppError


NODE_TOOLS = {
    'rename_node': ('node_rename_preview', 'new_name'),
    'reparent_node': ('node_reparent_preview', 'new_parent'),
    'delete_node': ('node_delete_preview', None),
}
REFACTORS = frozenset((*NODE_TOOLS, 'rename_file'))


class RefactorPlan(dict):
    """Keep the panel projection local to this result, outside the public JSON schema."""
    def __init__(self, plan, description):
        super().__init__(plan)
        self.description = description


def prepare(action, registry, call_tool, *, snapshot=None):
    kind = action['action']
    if kind not in REFACTORS:
        return None
    if kind == 'rename_file':
        target = 'judge' if snapshot is not None else 'assistant_plan'
        providers = [p for p in registry.contributions(target) if getattr(p, 'action', None) == kind]
        if len(providers) != 1:
            raise AppError('unavailable', 'Недоступна подготовка переноса файлов.')
        return providers[0].preview(action, snapshot=snapshot)

    tool, field = NODE_TOOLS[kind]
    args = dict(path=action.get('scene'), node=action.get('target_node_path') or action.get('node'))
    if field:
        args[field] = action.get(field)
    result = call_tool(tool, args)
    description = dict(scene=result['scene'], node_path=result['target_node_path'],
                       file_count=len(result['files']), diffs=[row['diff'] for row in result['files']])
    for key in ('new_name', 'new_parent', 'reference_count', 'affected_paths', 'deleted_nodes', 'warnings', 'scripts_only'):
        if key in result:
            description[key] = result[key]
    files = [dict(path=row['path'], before_bytes=b64decode(row['before_bytes'], validate=True),
                  after_bytes=b64decode(row['after_bytes'], validate=True)) for row in result['files']]
    return dict(files=files, warnings=result.get('warnings', []), description=description)
