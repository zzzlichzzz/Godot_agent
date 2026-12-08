"""Isolated animation draft: preview every current frame before one history edit or reject."""
import copy
from time import time
from python.kernel.errors import AppError
from python.modules.graphics.shared.history import fingerprint
from .commands import get
from .context import context
from python.modules.graphics.shared.document import identifier, text, integer
from .domain.operations import apply_batch
from .mcp import require
from .preview import preview, timeline


COMMON = {'command', 'identity', 'draft_id', 'request_id'}
FIELDS = {'draft_create': {'plan'}, 'draft_read': set(), 'draft_batch': {'expected_revision', 'operations'},
          'draft_preview': {'query'}, 'draft_diagnostics': set(), 'draft_offer': {'expected_revision', 'feedback'},
          'draft_reject': {'feedback'}}


def fail(message, code='invalid_input'):
    raise AppError(code, message)


def validate_args(args):
    if not isinstance(args, dict) or not isinstance(args.get('command'), str) or args.get('command') not in FIELDS:
        fail('Use a known animation AI command.')
    required = COMMON | FIELDS[args['command']]
    if set(args) != required: fail('Unknown/missing animation AI fields; no draft changed.')
    if not isinstance(args.get('identity'), dict) or set(args['identity']) != {'project_id', 'chat_id', 'session_id', 'document_id'}:
        fail('Complete animation identity required.')
    for value in args['identity'].values(): identifier(value)
    identifier(args['draft_id']); identifier(args['request_id'])
    if args['command'] in ('draft_offer', 'draft_reject'):
        feedback = args['feedback']
        if (not isinstance(feedback, dict) or set(feedback) != {'works', 'friction', 'limitations'} or
            any(not isinstance(feedback[k], str) or len(feedback[k]) > 2000 for k in feedback)):
            fail('Final feedback must contain works, friction and limitations text.')


def summary(draft):
    return dict(draft_id=draft['draft_id'], status=draft['status'], revision=draft['working']['revision'],
        timeline=timeline(draft['working']), seen_frames=sorted(draft['seen']), feedback=copy.deepcopy(draft.get('feedback')),
        commands=len(draft['receipts']))


def recheck(scope, store, ctx, args):
    ctx.port('animation_ai_authority').require(args['identity']['chat_id'])
    require(scope, store, ctx, args)


def execute(args, ctx):
    validate_args(args); authority = ctx.port('animation_ai_authority'); identity = args['identity']
    scope = authority.require(identity.get('chat_id') if isinstance(identity, dict) else None)
    if scope['draft_id'] != args['draft_id'] or scope['context']['identity'] != identity: fail('Foreign animation scope.', 'denied')
    store = ctx.port('animation_store')
    with store.locked():
        require(scope, store, ctx, args)
        drafts = ctx.port('animation_drafts'); draft = drafts.load(args['draft_id']); old_digest = store.digest(draft); command = args['command']
        before, session = get(args, store); digest = fingerprint(args); request = args['request_id']
        if draft:
            if draft['scope_hash'] != fingerprint(scope): fail('Draft belongs to another recipient.', 'denied')
            cached = draft['receipts'].get(request)
            if cached:
                if cached['digest'] != digest: fail('Animation request ID reused.', 'conflict')
                return copy.deepcopy(cached['result'])
            if len(draft['receipts']) >= 32:
                fail('Animation draft command budget exhausted.', 'unavailable')
            if len(draft['receipts']) >= 31 and command not in ('draft_offer', 'draft_reject'):
                fail('Reserve the final animation command for offer or reject.', 'unavailable')
            if draft.get('completion_digest') and draft['completion_digest'] != digest:
                fail('Offer is completing; retry the exact original request.', 'conflict')
        current = context(session.document, session.identity)
        if current != scope['context']:
            if command == 'draft_offer' and draft and draft.get('status') == 'open':
                expected = fingerprint(['replace', scope['context']['revision'], draft['working']])
                receipt_id = 'ai_' + args['draft_id'][:60]
                receipt = next((item for key, item in session.checkpoint()['receipts']
                                if key == receipt_id and item[0] == expected), None)
                proposed = copy.deepcopy(draft['working'])
                proposed['revision'] = scope['context']['revision'] + 1
                if receipt and receipt[1].get('revision') == proposed['revision'] and session.document == proposed:
                    recheck(scope, store, ctx, args)
                    draft['status'] = 'accepted'; draft['feedback'] = copy.deepcopy(args['feedback'])
                    reply = dict(summary(draft), applied=True, recovered=True,
                        working_revision=session.document['revision'])
                    draft['updated_at'] = time(); draft['receipts'][request] = dict(digest=digest, result=copy.deepcopy(reply))
                    recheck(scope, store, ctx, args)
                    drafts.save(args['draft_id'], old_digest, draft)
                    return reply
            fail('Animation working context changed; refresh before continuing.', 'stale_plan')
        if command == 'draft_read':
            if not draft: fail('Animation draft not found.', 'not_found')
            reply = summary(draft)
        elif not draft:
            if command != 'draft_create': fail('Create the animation draft first.', 'not_found')
            active = [item for key in drafts.ids() if (item := drafts.load(key))
                      and item.get('status') == 'open' and item.get('owner') == identity]
            if len(active) >= 2: fail('Limit: two active animation drafts per session.', 'unavailable')
            plan = args['plan']
            if not isinstance(plan, dict) or set(plan) != {'loop', 'frames'} or type(plan['loop']) is not bool:
                fail('Animation plan must contain loop and frames.')
            frames = plan['frames']
            if not isinstance(frames, list) or not 1 <= len(frames) <= 16: fail('Use 1..16 planned frames.')
            working = session.document; ops = [{'op': 'animation_set', 'changes': {'loop': plan['loop']}}]
            for index, frame in enumerate(frames):
                if not isinstance(frame, dict) or set(frame) != {'id', 'name', 'duration_ms'}: fail('Invalid frame plan')
                identifier(frame['id']); text(frame['name']); integer(frame['duration_ms'], 20, 2000, 'Frame duration')
                if index == 0:
                    if frame['id'] != working['frames'][0]['id']: fail('The first planned frame must match the source frame.')
                    ops.append({'op': 'frame_set', 'frame': frame['id'], 'changes': {'name': frame['name'], 'duration_ms': frame['duration_ms']}})
                    continue
                ops.append({'op': 'frame_add', **frame})
            working = apply_batch(working, ops)
            draft = dict(draft_id=args['draft_id'], owner=copy.deepcopy(identity), scope_hash=fingerprint(scope), status='open', created_at=time(),
                updated_at=time(), base_revision=session.document['revision'], working=working, seen=[], receipts={}, feedback=None)
            reply = summary(draft)
        else:
            if draft['status'] != 'open': fail('Animation draft is already complete.', 'conflict')
            if command == 'draft_create': fail('Animation draft already exists; use a fresh draft ID.', 'conflict')
            if command == 'draft_batch':
                if type(args['expected_revision']) is not int or args['expected_revision'] != draft['working']['revision']:
                    fail('Draft revision changed.', 'stale_plan')
                draft['working'] = apply_batch(draft['working'], args['operations'])
                draft['working']['revision'] += 1
                draft['seen'] = []
                reply = summary(draft)
            elif command == 'draft_preview':
                reply, covered = preview(draft['working'], args['query'])
                draft['seen'] = sorted(set(draft['seen']) | set(covered)); reply.update(summary(draft))
            elif command == 'draft_diagnostics': reply = summary(draft)
            elif command == 'draft_reject':
                draft['status'] = 'rejected'; draft['feedback'] = copy.deepcopy(args['feedback']); reply = summary(draft)
            else:
                if type(args['expected_revision']) is not int or args['expected_revision'] != draft['working']['revision']:
                    fail('Draft revision changed.', 'stale_plan')
                if set(draft['seen']) != {v['id'] for v in draft['working']['frames']}:
                    fail('Preview every current frame before applying.', 'denied')
                recheck(scope, store, ctx, args)
                draft['completion_digest'] = digest
                drafts.save(args['draft_id'], old_digest, draft)
                old_digest = store.digest(draft)
                receipt = session.replace(session.identity, scope['context']['revision'], 'ai_'+args['draft_id'][:60], draft['working'])
                recheck(scope, store, ctx, args)
                store.save(session.identity['document_id'], store.digest(before),
                    dict(before, session=session.checkpoint(), dirty=True))
                draft['status'] = 'accepted'; draft['feedback'] = copy.deepcopy(args['feedback'])
                reply = dict(summary(draft), applied=True, working_revision=receipt['revision'])
        recheck(scope, store, ctx, args)
        draft['updated_at'] = time(); draft['receipts'][request] = dict(digest=digest, result=copy.deepcopy(reply))
        drafts.save(args['draft_id'], old_digest, draft)
        return reply
