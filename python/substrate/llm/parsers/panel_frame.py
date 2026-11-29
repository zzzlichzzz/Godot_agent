"""Distinguish a terminal protocol block from an example in the delivered answer."""
import json
import re

from .panel_action_shape import attached_refs, bad_shape, valid_names


_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})([^\r\n]*)$')
_DONE = {'===DONE===', *(f'[{tag}]===DONE===[/{tag}]' for tag in ('code','b','i'))}
_REJECTED = '```agent_action\n{"action":null}\n```\n===DONE==='


def terminal_block(text):
    """Return (start, body), or (start, None) for an unfinished proposal."""
    opened = last = None
    pos = 0
    for line in text.splitlines(keepends=True):
        m = _FENCE.fullmatch(line.rstrip('\r\n'))
        if m:
            fence, info = m[1], m[2].strip()
            if opened is None:
                opened = (fence, info, pos, pos + len(line))
            elif fence[0] == opened[0][0] and len(fence) >= len(opened[0]) and not info:
                if opened[:2] == ('```', 'agent_action'):
                    last = (opened[2], text[opened[3]:pos], pos + len(line))
                opened = None
        pos += len(line)
    if opened and opened[:2] == ('```', 'agent_action'):
        return opened[2], None
    if last:
        tail=text[last[2]:].strip()
        if tail in _DONE | {''}:return last[:2]
        if attached_refs(last[1],tail):return last[0],last[1]+'\n'+tail
    return None


def contains_example(raw):
    return '```agent_action' in raw or '"action"' in raw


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
        elif fence is None and (line.strip()=='agent_actionКопироватьСкачать' or
                                line.endswith('```agent_action') and not line.lstrip().startswith(('>', '`','~'))):
            try: obj,_=json.JSONDecoder().raw_decode(raw[offset:].lstrip())
            except (ValueError,RecursionError): return False
            return isinstance(obj,dict) and isinstance(obj.get('action'),str)
    return False


def judgment_frame(raw, file_issue=None):
    # The legacy judge scans examples for JSON. A finished explanation is ranked
    # as prose; its original text is still used for selection and presentation.
    block = terminal_block(raw)
    if block and bad_shape(block[1]): return _REJECTED, None
    if block and block[1] and file_issue:
        # Check the same resolved refs/aliases as the native judge. Ranking must
        # be total for each branch; selection still returns the original text.
        from .parser_base import parse_action_json, split_net_text_and_action
        _,body=split_net_text_and_action(raw)
        action,error=parse_action_json(body) if body else (None,None)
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
        self._fallback_source = None
        self.accepted_frame = super().extract_answer_robust(*args, **kwargs)
        if self._fallback_source and self.accepted_frame:
            self.accepted_frame = dict(self.accepted_frame, source=self._fallback_source)
        return self.accepted_frame

    def extract_raw_fallback(self, driver):
        frame = super().extract_raw_fallback(driver)
        self._fallback_source = (frame or {}).get('source')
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
    block = terminal_block(raw)
    if block:
        start, body = block
        if bad_shape(body): return raw, raw[:start].rstrip(), {}, None, False
        actual, invalid = parser.parse_action_json(body) if body is not None else (None, 'incomplete action')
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
        if mark in raw and raw.count(mark)==1 and raw.split(mark)[1].strip() in _DONE | {''}:
            if bad_shape(frame['actionRaw']): return raw, text, {}, None, False
            return raw, text, action, error, False
        if mark in raw:
            from ..api.md_to_bbcode import escape
            blocks=iter(frame.get('actionBlocks') or [frame['actionRaw']])
            visible = re.sub(re.escape(mark), lambda _: '[code]'+escape(next(blocks,''))+'[/code]', raw)
            return visible, visible, None, None, True
        if site=='aistudio':quoted=True
    if quoted:
        return raw, raw, None, None, True
    return raw, text, action, error, False
