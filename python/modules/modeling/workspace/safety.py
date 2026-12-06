"""Native-only whole-source qualification and ordinary immutable repair drafts.

Numerical qualification never attests the renderer. This application only uses
declared public ports; the existing draft/file stores retain all effects/WAL.
"""
from copy import deepcopy
from hashlib import sha256
import json
from time import time
from python.kernel.errors import AppError
from .commands import get, opaque

PROFILE = 'godot463_compatibility_v1'
BASE = {'action', 'identity', 'expected_revision'}
REPAIR = {'request_id', 'selected_id', 'reference_id', 'finding_index'}


def request(value):
    if (not isinstance(value, dict) or set(value)-{'profile', 'motions', 'budgets'} or
            not isinstance(value.get('profile', PROFILE), str) or
            not 1 <= len(value.get('profile', PROFILE)) <= 128 or
            not isinstance(value.get('motions', []), list) or len(value.get('motions', [])) > 64 or
            not isinstance(value.get('budgets', {}), dict)):
        raise AppError('invalid_input', 'safety_request принимает только profile, motions и budgets нужного типа.')
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
        if len(raw.encode('utf-8')) > 65536:
            raise ValueError('request budget')
        value = json.loads(raw)
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise AppError('invalid_input', 'safety_request должен содержать ограниченные JSON-данные.') from None
    return dict(profile=value.get('profile', PROFILE), motions=value.get('motions', []), budgets=value.get('budgets', {}))


def qualify(core, document, normalized, store, ctx):
    document = core.validate(document)
    source = sha256(core.serialize(document)).hexdigest()
    report = ctx.port('modeling_safety').qualify(core, document, **normalized)
    # Invalid analysis budgets are not a claim that a valid local source is
    # invalid. Bind that early pure-owner refusal to this independently checked
    # document as well, without changing qualification, reasons or render proof.
    report = dict(report, document_valid=True, source_digest=source)
    return dict(report=report, source_digest=source, safety_request=normalized,
        request_digest=store.digest(dict(source_digest=source, safety_request=normalized)),
        renderer_qualification='unverified')


def revision(args, session):
    if type(args['expected_revision']) is not int or args['expected_revision'] < 0:
        raise AppError('invalid_input', 'Требуется целочисленная expected_revision.')
    if args['expected_revision'] != session.document['revision']:
        raise AppError('stale_plan', 'Документ изменён; обновите отчёт и выбранные детали.')


def unavailable(reason, **details):
    raise AppError('unavailable', 'Проверяемый кандидат/публикация сейчас недоступны.',
                   details=dict(reason=reason, **details))


def gate(args, core, session, store, ctx):
    bound = qualify(core, session.document, request(args['safety_request']), store, ctx)
    unavailable('unsafe_geometry' if bound['report']['qualification'] == 'unsafe'
                else 'renderer_premises_not_attested', identity=session.identity,
                revision=session.document['revision'], **bound)


def scope(core, base, candidate, selected, operations):
    if (not isinstance(operations, list) or len(operations) != 1 or
            not isinstance(operations[0], dict) or
            set(operations[0]) != {'op', 'ids', 'kind', 'space', 'value'} or
            any(operations[0].get(k) != v for k, v in dict(
                op='transform', ids=[selected], kind='translate', space='world').items())):
        raise AppError('conflict', 'Safety repair должен быть одним адресным world translate.')
    core.check_scope(base, candidate, [selected])
    original = {e['id']: e for e in base['elements']}
    checked = deepcopy(candidate)
    checked['revision'] = base['revision']
    checked['elements'] = [deepcopy(original[selected]) if e['id'] == selected else e
                           for e in checked['elements']]
    if core.serialize(checked) != core.serialize(base):
        raise AppError('conflict', 'Safety repair изменил reference, состав или другой исходник.')


def prepared_result(draft_id, base_revision, base_digest, metadata):
    return dict(draft_id=draft_id, origin='safety_repair', state='DRAFT',
        operations=metadata['proposal']['operations'], before_report=metadata['before_report'],
        candidate_report=metadata['candidate_report'], base_revision=base_revision, base_digest=base_digest,
        source_digest=metadata['source_digest'], request_digest=metadata['request_digest'],
        renderer_qualification='unverified')


def validate_draft(payload, core, store):
    """Recheck stored source/request/candidate binding, never accept caller proof."""
    try:
        draft = core.restore(payload['checkpoint'])
        base, metadata, creation = payload['checkpoint']['base_document'], payload['safety'], payload['create']
        source, candidate = (sha256(core.serialize(doc)).hexdigest() for doc in (base, draft.document))
        normalized = request(creation.get('safety_request', {}))
        expected_id = 'repair_'+store.digest(dict(identity=creation['identity'], request_id=creation['request_id']))[:40]
        if (payload['origin'] != 'safety_repair' or payload['owner'] != creation['identity'] or
                metadata['creation_digest'] != store.digest(creation) or
                draft.owner_identity != payload['owner'] or draft.draft_id != expected_id or
                source != draft.base_digest or source != payload['base_digest'] or
                base['revision'] != payload['base_revision'] or
                creation['expected_revision'] != base['revision'] or
                metadata['source_digest'] != source or metadata['candidate_digest'] != candidate or
                metadata['before_report']['source_digest'] != source or
                metadata['candidate_report']['source_digest'] != candidate or
                metadata['safety_request'] != normalized or metadata['request_digest'] != store.digest(
                    dict(source_digest=source, safety_request=normalized))):
            raise ValueError('binding')
        proposal = metadata['proposal']
        if (proposal['source_digest'] != source or proposal['selected'] != creation['selected_id'] or
                proposal['reference'] != creation['reference_id'] or
                proposal['finding_index'] != creation['finding_index'] or
                payload['prepared_result'] != prepared_result(expected_id, base['revision'], source, metadata) or
                any(report['renderer_evidence'] != 'not_attested' or
                    report['claim'] != 'conditional_world_baked_numeric_model'
                    for report in (metadata['before_report'], metadata['candidate_report']))):
            raise ValueError('evidence')
        operations = proposal['operations']
        scope(core, base, draft.document, creation['selected_id'], operations)
        replayed, _ = core.apply(base, operations, creation['request_id'])
        if core.serialize(replayed) != core.serialize(draft.document):
            raise ValueError('candidate')
        return draft
    except (AppError, KeyError, TypeError, ValueError, AttributeError):
        raise AppError('conflict', 'Повреждена привязка safety draft к исходнику/запросу.') from None


def accepted(payload, core, document, store, ctx):
    bound = qualify(core, document, payload['safety']['safety_request'], store, ctx)
    return dict(origin='safety_repair', safety_report=bound['report'], renderer_qualification='unverified')


def execute(args, core, store, ctx):
    action = args['action']
    required = BASE | (REPAIR if action == 'safety_repair_prepare' else set())
    if not required <= set(args) or set(args)-required-{'safety_request'}:
        raise AppError('invalid_input', 'Некорректные поля ручного safety action.')
    normalized = request(args.get('safety_request', {}))
    _, session = get(args, core, store)
    if action == 'safety_report':
        revision(args, session)
        return dict(identity=session.identity, revision=session.document['revision'],
                    **qualify(core, session.document, normalized, store, ctx))
    request_id, selected, reference = (opaque(args[key]) for key in ('request_id', 'selected_id', 'reference_id'))
    if type(args['finding_index']) is not int or args['finding_index'] < 0:
        raise AppError('invalid_input', 'finding_index должен быть неотрицательным целым.')
    drafts = ctx.port('modeling_drafts')
    draft_id = 'repair_'+store.digest(dict(identity=session.identity, request_id=request_id))[:40]
    previous = drafts.load(draft_id)
    if previous is not None:
        if (previous.get('owner') != session.identity or previous.get('origin') != 'safety_repair' or
                previous.get('create') != args):
            raise AppError('conflict', 'Request ID/draft уже связан с другим неизменяемым запросом.')
        validate_draft(previous, core, store)
        return deepcopy(previous['prepared_result'])
    revision(args, session)
    document = session.document
    before = qualify(core, document, normalized, store, ctx)
    proposal = ctx.port('modeling_safety').propose_repair(core, document, before['report'],
                                                       selected, reference, args['finding_index'])
    if proposal.get('status') != 'proposed':
        unavailable(proposal.get('reason', 'repair_not_proposed'), **before)
    draft = session.fork(session.identity, draft_id)
    draft.transact(draft.identity, args['expected_revision'], request_id, proposal['operations'])
    scope(core, document, draft.document, selected, proposal['operations'])
    candidate = qualify(core, draft.document, normalized, store, ctx)
    metadata = dict(source_digest=before['source_digest'], request_digest=before['request_digest'],
        creation_digest=store.digest(args),
        candidate_digest=candidate['source_digest'], safety_request=normalized,
        before_report=before['report'], candidate_report=candidate['report'], proposal=proposal)
    result = prepared_result(draft_id, document['revision'], draft.base_digest, metadata)
    payload = dict(status='open', owner=session.identity, created_at=time(), scope=None, origin='safety_repair',
        create=deepcopy(args), base_revision=document['revision'], base_digest=draft.base_digest,
        checkpoint=core.checkpoint(draft), safety=metadata, prepared_result=result)
    validate_draft(payload, core, store)
    drafts.prune_completed()
    active = [p for id in drafts.ids() if (p := drafts.load(id)) and
              p.get('status') == 'open' and p.get('owner') == session.identity]
    if len(active) >= 2:
        unavailable('active_draft_quota')
    drafts.save(draft_id, None, payload)
    return deepcopy(result)
