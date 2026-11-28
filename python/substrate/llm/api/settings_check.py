"""Read-only preflight within the same external config scope as the native setters."""
from urllib.parse import urlsplit
from python.kernel.errors import AppError


def validate(data):
    from . import api_keys as keys, providers
    pid=data.get('provider','').strip()
    if pid and providers.get_provider(pid) is None:raise AppError('invalid_input','Неизвестный провайдер.')
    if 'delete_key_index' in data and not 0<=data['delete_key_index']<len(keys._key_records(pid)):
        raise AppError('invalid_input','Такого ключа в списке нет.')
    url=data.get('base_url','').strip()
    if url:
        try:
            parts=urlsplit(url);port=parts.port
            valid=(not keys.validate_base_url(url)[1] and parts.hostname and not parts.username and not parts.password
                   and not any(c.isspace() or ord(c)<32 for c in url) and port!=0)
        except ValueError:valid=False
        if not valid:raise AppError('invalid_input','Нужен корректный HTTP(S)-адрес провайдера.')
    if 'proxy' not in data:return
    proxy=data['proxy'];prior=keys.get_proxy();host=proxy.get('host',prior['host'])
    try:
        parsed,_,error=keys.parse_proxy_host(host)
        valid=not error and not any(c.isspace() or ord(c)<32 or c=='@' for c in host)
    except ValueError:valid=False
    if not valid or (proxy.get('enabled',prior['enabled']) and not parsed):
        raise AppError('invalid_input','Укажите корректный адрес прокси.')
