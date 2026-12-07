"""One scoped AI implementation for MCP/browser/API; private WAL before results."""
import copy
from time import time
from python.kernel.errors import AppError
from .commands import get, fail
from .session import fingerprint
from .ai_context import context
from .ai_preview import preview
from .domain.workflow import begin, change, advance, inspect_stage
from .domain.comparison import snapshot, pair
from .ai_mcp import require as require_mcp
from .ai_fields import validate


def result(draft, *, include_region_runs=False):
    reply = dict(inspect_stage(draft['workflow'], include_region_runs=include_region_runs),
                draft_id=draft['draft_id'], status=draft['status'],
                roles=copy.deepcopy(draft['workflow']['roles']))
    available = pair(draft['workflow'], draft.get('comparison_base'))
    if available: reply['comparison_pair'] = available
    return reply


def execute(args, ctx):
    validate(args)
    identity=args['identity']; authority=ctx.port('graphics_ai_authority')
    scope=authority.require(identity.get('chat_id') if isinstance(identity,dict) else None)
    if scope['draft_id']!=args['draft_id'] or scope['context']['identity']!=identity:
        fail('Foreign Graphics context/draft.', 'denied')
    store=ctx.port('graphics_store')
    with store.locked(): return locked(args,ctx,scope,store)


def locked(args,ctx,scope,store):
    require_mcp(scope,store,ctx,args)
    drafts=ctx.port('graphics_drafts'); draft=drafts.load(args['draft_id']); command=args['command']
    before,session=get(args,store); request=args['request_id']; digest=fingerprint(args)
    from .domain.document import identifier
    identifier(request); identifier(args['draft_id'])
    scope_hash=fingerprint(scope)
    if draft:
        if draft['scope_hash']!=scope_hash: fail('Draft belongs to different approved recipient.', 'denied')
        cached=draft['receipts'].get(request)
        if cached:
            if cached['digest']!=digest: fail('Graphics AI request ID reused.', 'conflict')
            return copy.deepcopy(cached['result'])
    if context(session.document,identity=session.identity)!=scope['context'] and command!='draft_offer':
        fail('Working artwork changed after approval.', 'stale_plan')
    if not draft:
        if command!='draft_create': fail('Create the approved draft first.', 'not_found')
        plan=args['plan']
        if not isinstance(plan,dict) or set(plan) not in ({'roles','brief','light'}, {'roles','brief','light','edit'}):
            fail('Use roles,brief,light and optional edit in the drawing plan.')
        if 'edit' in plan and not isinstance(plan['edit'],dict): fail('Edit must be a bounded correction object.')
        drafts.prune_completed()
        if sum(drafts.load(k).get('status')=='open' for k in drafts.ids())>=2: fail('Two active drawing drafts; reject one.', 'unavailable')
        after=dict(draft_id=args['draft_id'],scope_hash=scope_hash,status='open',created_at=time(),updated_at=time(),
            workflow=begin(session.document,**plan),receipts={},stages=[],seen_revision=-1,seen=[])
        reply=result(after)
    else:
        if draft['status']!='open': fail('Drawing draft is already complete.', 'conflict')
        if len(draft['receipts'])>=31 and command not in ('draft_offer','draft_reject'):
            fail('Reserve final command for offer/reject.', 'unavailable')
        after=copy.deepcopy(draft)
        try: reply=transition(args,after,ctx,scope,before,session,store)
        except AppError as error:
            if isinstance(error.details,dict) and error.details.get('reason') in (
                    'protected_pixels_changed','region_overlap','region_transfer_source_mismatch','local_edit_escaped',
                    'silhouette_move_source_empty','silhouette_move_out_of_bounds','silhouette_move_destination_occupied',
                    'silhouette_expand_occupied'):
                error.details.update(current_revision=draft['workflow']['document']['revision'],draft_unchanged=True)
            raise
    ctx.port('graphics_ai_authority').require(session.identity['chat_id'])
    after['updated_at']=time(); after['receipts'][request]=dict(digest=digest,result=copy.deepcopy(reply))
    drafts.save(args['draft_id'],store.digest(draft) if draft else None,after)
    return reply


def transition(args,draft,ctx,scope,before,session,store):
    command=args['command']; wf=draft['workflow']; revision=wf['document']['revision']
    if 'expected_revision' in args and (type(args['expected_revision']) is not int or args['expected_revision']!=revision):
        raise AppError('stale_plan','Draft revision changed.',
            hint='Use draft_read with a fresh request_id, then the returned revision. Inspect current pixels before retrying; never assume revision zero.',
            details=dict(current_revision=revision,expected_revision=args['expected_revision'],draft_unchanged=True))
    if command=='draft_create': fail('Draft already exists; use a new request for edits.', 'conflict')
    if command=='draft_read':
        return result(draft, include_region_runs=args.get('query',{}).get('include_region_runs',False))
    if command=='draft_diagnostics': return result(draft)
    if command=='draft_preview':
        reply,covered=preview(wf,args['query'],comparison_base=draft.get('comparison_base'))
        if draft['seen_revision']!=revision: draft['seen']=[]
        draft['seen_revision']=revision; draft['seen']=sorted(set(draft['seen'])|set(covered))
        return dict(reply,draft_id=draft['draft_id'])
    if command in ('draft_advance','draft_offer'):
        if draft['seen_revision']!=revision or len(draft['seen'])!=wf['document']['width']*wf['document']['height']:
            fail('Inspect all current-revision tiles with draft_preview before advancing/applying.', 'denied')
    if command=='draft_batch':
        draft['workflow']=change(wf,args['operations'],editable_runs=args.get('query',{}).get('editable_runs'))
        draft['comparison_base']=snapshot(wf,draft['workflow'])
    elif command=='draft_advance':
        draft.pop('comparison_base',None)
        next_wf=advance(wf); draft['stages'].append(copy.deepcopy(wf)); draft['workflow']=next_wf
    elif command=='draft_back':
        if not draft['stages']: fail('No earlier drawing stage.', 'unavailable')
        draft.pop('comparison_base',None)
        draft['workflow']=draft['stages'].pop(); draft['workflow']['document']['revision']=revision+1
    elif command=='draft_reject':
        draft.pop('comparison_base',None); draft['status']='rejected'
    elif command=='draft_offer':
        if wf['phase']!='ready': fail('Complete all drawing stages first.', 'denied')
        inspect_stage(wf)
        ctx.port('graphics_ai_authority').require(session.identity['chat_id'])
        receipt=session.replace(session.identity,scope['context']['revision'],'ai_'+draft['draft_id'][:60],wf['document'])
        store.save(session.identity['document_id'],store.digest(before),dict(before,session=session.checkpoint(),dirty=True))
        draft['status']='accepted'
        return dict(result(draft),applied=True,working_revision=receipt['revision'])
    return result(draft)
