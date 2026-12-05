"""Distinguish a terminal protocol block from an example in the delivered answer."""
import json
import re

from .panel_action_shape import attached_refs, bad_shape, valid_names
from .action_spellings import SPELLINGS, canonical_body, normalize, unique
from .response_safety import parse_action
from .parser_base import missing_ref_bodies


_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})([^\r\n]*)$')
_DONE = {'===DONE===', *(f'[{tag}]===DONE===[/{tag}]' for tag in ('code','b','i'))}
_REJECTED = '```agent_action\n{"action":null}\n```\n===DONE==='
_RENDERED_LABELS = {label+'КопироватьСкачать' for label in SPELLINGS}
_ATTACHED_FENCES = tuple('```'+label for label in SPELLINGS)


def _terminal(text, *, canonicalize=True):
    """Return (frame, (start, body)) for the final explicit protocol block only."""
    opened = last = None
    pos = 0
    for line in text.splitlines(keepends=True):
        m = _FENCE.fullmatch(line.rstrip('\r\n'))
        if m:
            fence, info = m[1], m[2].strip()
            if opened is None:
                opened = (fence, info, pos, pos + len(line))
            elif fence[0] == opened[0][0] and len(fence) >= len(opened[0]) and not info:
                if opened[1].lower() in SPELLINGS:
                    last = (opened, pos, pos + len(line))
                opened = None
        pos += len(line)
    if opened and opened[1].lower() in SPELLINGS:
        return text, (opened[2], None)
    if last:
        (_, label, start, begin), end, after = last
        body, tail = text[begin:end], text[after:].strip()
        if tail not in _DONE | {''} and not tail.startswith('==='): return text, None
        canonical = canonical_body(body, alias_label=label.lower() != 'agent_action')
        if tail not in _DONE | {''} and not attached_refs(canonical,tail): return text, None
        if not canonicalize:
            return text, (start, body if tail in _DONE | {''} else body+'\n'+tail)
        closing = text[end:after]
        ending = closing[len(closing.rstrip('\r\n')):]
        frame = text[:start]+'```agent_action\n'+canonical+('' if canonical.endswith('\n') else '\n')+'```'+ending+text[after:]
        return frame, (start, canonical if tail in _DONE | {''} else canonical+'\n'+tail)
    return text, None


def contains_example(raw):
    return any('```'+key in raw or '"'+key+'"' in raw for key in SPELLINGS)


def arena_thinking(raw):
    return raw.lstrip().partition('\n')[0].rstrip() == 'рівеньthinking'


def lost_boundary(raw):
    """Recognise two renderer artefacts only as a request to clarify, never as an action."""
    if raw.rstrip().endswith(tuple(_DONE)): return False
    fence=None; offset=0
    for row in raw.splitlines(keepends=True):
        offset+=len(row); line=row.rstrip('\r\n'); match=_FENCE.fullmatch(line)
        if match:
            if fence is None: fence=match[1]
            elif match[1][0]==fence[0] and len(match[1])>=len(fence) and not match[2].strip(): fence=None
        elif fence is None and (line.strip() in _RENDERED_LABELS or
                                line.endswith(_ATTACHED_FENCES) and not line.lstrip().startswith(('>', '`','~'))):
            try:
                obj,_=json.JSONDecoder(object_pairs_hook=unique).raw_decode(raw[offset:].lstrip())
                normalize(obj)
            except (ValueError,RecursionError): return False
            return isinstance(obj,dict) and isinstance(obj.get('action'),str)
    return False


def rejection_diagnostic(raw, framed, splitter, parser):
    """Preserve a rejection's real cause only after proving there is no action.

    The caller passes its exact native callables and disables sample persistence
    while holding its binding lock. No fallback or executable object may reach
    the native judge through this diagnostic-only route.
    """
    if framed != _REJECTED: return framed
    try:
        _, body = splitter(raw)
        if not body: return framed
        action, error = parser(body)
    except (ValueError, RecursionError, TypeError):
        return framed
    absent = action is None and type(error) is str and bool(error)
    empty = type(action) is dict and action == {'action': ''} and error is None
    return raw if absent or empty else framed


def judgment_frame(raw, file_issue=None):
    # The legacy judge scans examples for JSON. A finished explanation is ranked
    # as prose; its original text is still used for selection and presentation.
    try: raw, block = _terminal(raw)
    except (ValueError, RecursionError): return _REJECTED, None
    if block and bad_shape(block[1]): return _REJECTED, None
    if block and block[1] and file_issue:
        # Check the same resolved refs/aliases as the native judge. Ranking must
        # be total for each branch; selection still returns the original text.
        from . import parser_base
        _,body=parser_base.split_net_text_and_action(raw)
        action,error=parse_action(parser_base,body) if body else (None,None)
        if error: return _REJECTED, None
        if not error and action is not None:
            if not valid_names(action):
                # A truncated name that native recovery turns into empty text
                # already has a stable, blocking native schema finding.
                if isinstance(action,dict) and action.get('action')=='': return raw, None
                return _REJECTED, None
            issue=file_issue(action,native_types_only=True)
            if issue: return _REJECTED, (action, issue)
            name=action['action']
            if name in ('read_file','read_function') and 'paths' in action and (not isinstance(action['paths'],list) or not all(isinstance(p,str) for p in action['paths'])):
                return _REJECTED, (action, name+': поле paths должно быть списком путей.')
            if name in ('list_files','list_scene'):
                for field in ('dir','path'):
                    if field in action and not isinstance(action[field],str): return _REJECTED, (action, name+': проверь текстовое поле '+field+'.')
    if contains_example(raw) and block is None:
        return ('Пояснение.\n===DONE===' if raw.rstrip().endswith(tuple(_DONE)) else 'Пояснение.'), None
    return raw, None


class PanelFrame:
    """Keep the exact winning extraction, before native loose-JSON salvage runs."""
    accepted_frame = None

    def wait_for_new_answer(self, *args, **kwargs):
        self.accepted_frame = super().wait_for_new_answer(*args, **kwargs)
        return self.accepted_frame

    def extract_answer_robust(self, *args, **kwargs):
        self._fallback_meta = {}
        self.accepted_frame = super().extract_answer_robust(*args, **kwargs)
        if self._fallback_meta and self.accepted_frame:
            self.accepted_frame = dict(self.accepted_frame, **self._fallback_meta)
        return self.accepted_frame

    def extract_raw_fallback(self, driver):
        frame = super().extract_raw_fallback(driver)
        self._fallback_meta = {k:frame[k] for k in ('source','domTerminal') if frame and k in frame} if (frame or {}).get('source') else {}
        return frame


def classify(site, adapter, raw, text, action, parser):
    """Return raw, visible text, action, parse error, literal-report flag."""
    frame = getattr(adapter, 'accepted_frame', None)
    chosen = getattr(adapter, 'choices', None)
    error = action.get('error') if isinstance(action,dict) and action.get('action') == 'parse_error' else None
    if chosen and chosen.frame:
        raw = chosen.text
        if not raw: return raw, text, action, error, False
    elif frame:
        raw = frame.get('source') or frame.get('text') or raw
    if site in ('arena','arena_battle') and arena_thinking(raw):
        return '', '', None, 'thinking_without_answer', False
    if site == 'qwen':
        from .qwen_rename import rename_block
        legacy = rename_block(raw)
        if legacy and legacy[1] == action: raw = legacy[2]
    original = raw
    flat_dom = frame and site in ('deepseek','aistudio') and (not frame.get('source') or frame.get('domTerminal') is False)
    try: raw, block = _terminal(raw)
    except (ValueError, RecursionError):
        if flat_dom: return original, original, None, None, True
        return raw, '', None, 'invalid or conflicting action fields', False
    if block:
        start, body = block
        if raw != original and flat_dom:
            # Flattened prose can contain a quoted literal fence. The HTML
            # extractor supplies a separate actionRaw for a real labelled block.
            return original, original, None, None, True
        if bad_shape(body): return raw, raw[:start].rstrip(), {}, None, False
        actual, invalid = parse_action(parser, body) if body is not None else (None, 'incomplete action')
        if raw != original and not invalid and not error:
            # The old extractor can return no action, the original object or the
            # already judged canonical one. Never replace a different selection.
            if action is None or action == actual or _equivalent(action, original, parser): action = actual
        if invalid or not actual or actual != action:
            return raw, text, None, invalid or 'action differs from terminal block', False
        return raw, raw[:start].rstrip(), actual, None, False
    quoted = contains_example(raw)
    if quoted and lost_boundary(raw): return raw, raw, None, 'lost_proposal_boundary', False
    if frame and (frame.get('source') or site == 'qwen' or not frame.get('actionRaw')):
        # No dedicated proposal: the legacy plain-stream JSON recovery is not evidence.
        quoted = quoted or bool(action and not error)
    if frame and frame.get('actionRaw') and site in ('deepseek','aistudio'):
        mark = '[color=#888888]— агент предлагает действие (см. ниже) —[/color]'
        if mark in raw and raw.count(mark)==1:
            tail = raw.partition(mark)[2].strip()
            tail_lines=[line.strip() for line in tail.splitlines() if line.strip()]
            if tail_lines and tail_lines[-1] not in _DONE:
                # A real DOM proposal followed by commentary is not a terminal
                # action frame. Ask the model to resend it in protocol order;
                # never demote it to a completed prose answer or execute it.
                # Missing/invalid reference bodies may already have produced a
                # parse error. They need correction, not silent demotion either.
                return raw, text, None, 'lost_proposal_boundary', False
        if mark in raw and raw.count(mark)==1 and (not tail_lines or tail_lines[-1] in _DONE):
            source = frame['actionRaw']
            if missing_ref_bodies(source, source):
                return raw, text, None, 'lost_proposal_boundary', False
            try: body = canonical_body(source, alias_label=frame.get('actionLabel','agent_action') != 'agent_action')
            except (ValueError, RecursionError): return raw, text, None, 'invalid or conflicting action fields', False
            if bad_shape(body): return raw, text, {}, None, False
            if not error and (body != source or action is None):
                actual, invalid = parse_action(parser, body)
                if invalid or (action is not None and action != actual and action != parse_action(parser, source)[0]):
                    return raw, text, None, 'action differs from terminal block', False
                action = actual
            # Rebuild the dedicated DOM card, not the extractor's placeholder.
            # Keep a marker only if it was actually present, including the known
            # DONE-before-card order; appending a fence must not bury that marker.
            before, _, tail = raw.partition(mark)
            before, tail = before.rstrip(), tail.strip()
            last = before.rsplit('\n', 1)[-1]
            if not tail and last in _DONE:
                before, tail = before[:-len(last)].rstrip(), last
            # Explanatory prose is display-only. Keep the raw proposal in a
            # canonical fence so the judge sees an action followed directly by
            # its terminal marker.
            terminal='\n===DONE===' if tail in _DONE or (tail_lines and tail_lines[-1] in _DONE) else ''
            framed = (before+'\n```agent_action\n'+body.rstrip()+'\n```'+terminal).lstrip()
            return framed, text, action, error, False
        if mark in raw:
            from ..api.md_to_bbcode import escape
            blocks=iter(frame.get('actionBlocks') or [frame['actionRaw']])
            visible = re.sub(re.escape(mark), lambda _: '[code]'+escape(next(blocks,''))+'[/code]', raw)
            return visible, visible, None, None, True
        if site=='aistudio':quoted=True
    if quoted:
        return raw, raw, None, None, True
    return raw, text, action, error, False


def _equivalent(action, original, parser):
    if not isinstance(action, dict): return False
    # Replay the exact selected source: legacy coercion can replace singleton
    # paths before it knows an aliased action name. Re-serializing that lossy
    # intermediate object cannot prove equivalence to the canonical proposal.
    try: _, block = _terminal(original, canonicalize=False)
    except (ValueError, RecursionError): return False
    return bool(block and block[1] and parse_action(parser, block[1]) == (action, None))
