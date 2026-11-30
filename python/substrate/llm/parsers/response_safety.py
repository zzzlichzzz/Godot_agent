"""Contain malformed model data at the parsing boundary, not transport or tool failures."""
from contextlib import contextmanager

FORMAT_ERRORS = (TypeError, ValueError, RecursionError, OverflowError)
INVALID = 'invalid model response format'


@contextmanager
def guarded_parser(parser):
    """Scope the legacy callback under the gateway's existing adapter-state lock."""
    original = parser.parse_action_json
    def guarded(source):
        try:
            return original(source)
        except FORMAT_ERRORS:
            return None, INVALID
    parser.parse_action_json = guarded
    try:
        yield
    finally:
        parser.parse_action_json = original


def parse_action(parser, source):
    try:
        return parser.parse_action_json(source)
    except FORMAT_ERRORS:
        return None, INVALID


def api_reply(parser, reply, max_chars):
    raw = text = reason = ''
    action = None
    error = INVALID
    if isinstance(reply, dict):
        raw = reply.get('raw')
        text = reply.get('text')
        reason = reply.get('finish_reason')
        if (raw is None or isinstance(raw, str)) and (text is None or isinstance(text, str)) and (reason is None or isinstance(reason, str)):
            raw, text, reason = (raw or '')[:max_chars], (text or '')[:max_chars], reason or ''
            try:
                best = parser.select_best_answer_variant([('api', raw or text)])
                text, body = parser.split_net_text_and_action(best[1])
                action, error = parse_action(parser, body) if body else (None, None)
            except FORMAT_ERRORS:
                text, action, error = '', None, INVALID
        else:
            raw = text = reason = ''
    else:
        raw = text = reason = ''
    return dict(text=text, raw=raw, action=action, done=parser.DONE_MARKER in raw,
                finish_reason=reason, parse_error=error or '')
