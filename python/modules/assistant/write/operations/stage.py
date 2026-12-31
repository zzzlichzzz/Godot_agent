"""Read native deltas -> preview in existing WAL. Never writes project files."""
from python.kernel.approval import policy_snapshot
from python.kernel.errors import AppError
from python.kernel.csharp_transfer import (rename_analysis_fingerprint,
    require_safe_rename_analysis, symbol_rename_queries)
from ...shared import refactors
from ..domain.core import validate_action, compile_plan, timestamp
from ..domain.rename_guards import complete
from ..domain.request_shape import INPUT_HINT
from ..domain.packages import stage_manifest

def call(args,ctx):
    action=validate_action(_action(args));lock=ctx.port('lock')
    if not lock.acquire(): raise AppError('conflict','проект занят')
    try:
        return prepare(action,ctx)
    finally: lock.release()

def prepare(action,ctx,*,package=None,plan_id=None):
    """Caller holds the project lock; unchanged guards never become effects."""
    if action['action'] in refactors.REFACTORS:
        prepared = refactors.prepare(action, ctx.registry, ctx.call_tool)
        plan = stage_deltas(action, ctx, prepared, package=package, plan_id=plan_id)
        return refactors.RefactorPlan(plan, prepared['description'])
    rename_checks=[]
    for query in symbol_rename_queries(action):
        analysis=ctx.call_tool('analyze_rename',query)
        require_safe_rename_analysis(analysis)
        rename_checks.append({'query':query,'fingerprint':rename_analysis_fingerprint(analysis)})
    prepared=ctx.port('native_planner').prepare(action,allow_addons=ctx.path_policy.allow_addons,
                                               allow_self_edit=ctx.path_policy.allow_self_edit)
    return stage_deltas(action,ctx,prepared,package=package,plan_id=plan_id,
                        rename_checks=rename_checks)


def stage_deltas(action,ctx,prepared,*,package=None,plan_id=None,rename_checks=()):
    """Journal internal or native deltas under the caller's project lock."""
    for path in [item['path'] for item in prepared['files']]+prepared.get('parents',[]):
        rel=path[6:] if path.startswith('res://') else ''
        reason=ctx.path_policy.deny_reason(rel)
        if reason or rel.casefold().split('/')[-1]=='plugin.cfg' or rel.casefold().split('/')[0] in ('.agent_history','.godot'):
            raise AppError('denied','путь плана закрыт: '+path)
    policy=policy_snapshot(ctx.path_policy)
    if action['action']=='rename_symbol': complete(prepared,action)
    if package is not None:
        from .package_guards import protect
        protect(ctx,prepared['files'],package)
    plan,diffs=compile_plan(prepared['files'],action,policy,plan_id or ctx.ids('plan'),prepared.get('parents',[]),package)
    if plan.steps:
        ctx.port('journal').write_prepared(plan.as_dict(),{'tool':'assistant.write','requires_confirmation':True,'action':action,
            'policy':policy,'created_at':timestamp(ctx.clock.now_iso()),'diffs':diffs,'warnings':prepared.get('warnings',[]),
            'rename_checks':list(rename_checks),
            **({'package':package} if package is not None else {})})
    return {'state':'PREPARED' if plan.steps else 'ALREADY_SATISFIED','plan_id':plan.plan_id,
            'digest':plan.digest,'diffs':diffs,'steps_count':len(plan.steps),'confirm_ttl':plan.confirm_ttl,
            'warnings':[str(w) for w in prepared.get('warnings',[])],
             **({'batch':dict(id=package['ids'][0],index=package['index']+1,total=len(package['stages']),
                              stages=stage_manifest(package['stages']))} if package is not None else {})}


def _action(args):
    # The kernel validates the field schemas; enforce the exclusive choices here.
    if set(args) == {'action'}:
        return args['action']
    if set(args) != {'operations'}:
        raise AppError('invalid_input', 'укажите ровно одно поле: action или operations', hint=INPUT_HINT)
    operations = []
    for item in args['operations']:
        if len(item) != 1:
            raise AppError('invalid_input', 'в каждом элементе operations требуется ровно одна операция', hint=INPUT_HINT)
        kind, fields = next(iter(item.items()))
        operations.append(dict(fields, action=kind))
    return {'action': 'transaction', 'operations': operations}
