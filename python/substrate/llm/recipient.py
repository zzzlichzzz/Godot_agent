"""Validate the public destination without exposing credentials or making requests."""
from urllib.parse import urlsplit
from python.kernel.errors import AppError


def public_endpoint(endpoint):
    parsed=urlsplit(endpoint)
    if parsed.scheme not in ('http','https') or not parsed.hostname or any((
            parsed.username,parsed.password,parsed.query,parsed.fragment)):
        raise AppError('unavailable','Нельзя безопасно показать получателя modeling context.')
    return endpoint
