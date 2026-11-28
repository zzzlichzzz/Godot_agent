"""Distinguish a terminal protocol block from an example in the delivered answer."""
import re

from .panel_action_shape import bad_shape


_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})([^\r\n]*)$')
_DONE = {'===DONE===', *(f'[{tag}]===DONE===[/{tag}]' for tag in ('code','b','i'))}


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
    if last and text[last[2]:].strip() in _DONE | {''}:
        return last[:2]
    return None


def contains_example(raw):
    return '```agent_action' in raw or '"action"' in raw


def judgment_text(raw):
    # The legacy judge scans examples for JSON. A finished explanation is ranked
    # as prose; its original text is still used for selection and presentation.
    block = terminal_block(raw)
    if block and bad_shape(block[1]):
        # Rank as a rejected schema without passing unhashable names or scavenged
        # nested commands to the frozen judge. Selection keeps the original text.
        return '```agent_action\n{"action":null}\n```\n===DONE==='
    if contains_example(raw) and block is None:
        return 'Пояснение.\n===DONE===' if raw.rstrip().endswith(tuple(_DONE)) else 'Пояснение.'
    return raw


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
