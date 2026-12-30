"""No IO/import side effects; flags belong to the caller's PathPolicy."""
from python.kernel.errors import AppError
from .behavior import check

MAX_TEXT = 200000


def request(args, policy):
    if not isinstance(args, dict) or set(args) - {'scenario'} != {'full_text'}:
        raise AppError('invalid_input', 'ожидаются full_text и необязательный scenario')
    if 'scenario' in args:
        check(args['scenario'])
    text = args['full_text']
    if not isinstance(text, str) or not (1 <= len(text) <= MAX_TEXT) or '\x00' in text:
        raise AppError('invalid_input', 'full_text должен содержать 1..200000 символов без NUL')
    return text, bool(policy.allow_addons), bool(policy.allow_self_edit)
