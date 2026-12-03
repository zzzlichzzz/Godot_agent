"""Public, credential-free recipient metadata; no provider request or new permission."""
from python.kernel.errors import AppError
from python.substrate.llm.recipient import public_endpoint


def describe(record,chat_id):
    if not record or record.get('id')!=chat_id:
        raise AppError('conflict','Сначала выберите чат назначения в панели.')
    if record.get('kind')=='api':
        from python.substrate.llm.api import api_keys,providers
        provider,model=record.get('provider'),record.get('model')
        if not provider or not model:
            raise AppError('unavailable','Перед modeling выберите провайдера и модель этого чата.')
        endpoint=public_endpoint(providers.base_url_for(provider))
        return dict(kind='api',provider=api_keys.redact(provider),model=api_keys.redact(model),
                    endpoint=api_keys.redact(endpoint))
    from .saved_page import site_for_record
    site=site_for_record(record)
    if not site:
        raise AppError('unavailable','Сайт выбранного чата недоступен.')
    return dict(kind='site',site_id=site['id'],endpoint=site['new_chat_url'])
