"""Validate the panel's native control messages before starting native work."""
from python.kernel.errors import AppError
from flask import current_app, g, has_request_context, jsonify, request


def desktop_browser_wait(wait):
    # Legacy navigation converts browser errors to text (or a readable history).
    # Carry the optional desktop remedy on this request only, never on the shared gateway.
    def wait_for_browser(*args, **kwargs):
        try: return wait(*args, **kwargs)
        except RuntimeError as exc:
            if has_request_context(): g.browser_setup = getattr(exc, 'browser_setup', None)
            raise
    return wait_for_browser


def bind(app, refs, session=None):
    refs.state.wait_driver = desktop_browser_wait(refs.state.wait_driver)
    @app.before_request
    def enter_native_scope():
        if request.blueprint!=refs.routes.chats_bp.name and request.endpoint not in ('dashboard_data','log_errors','rebuild'):
            return
        if session is not None and request.path in ('/chats/new','/chats/open','/chats/delete','/chats/model'):
            # Resolve pending previews before navigation; do not silently orphan a write.
            with session.lock:
                if session.pending is not None:
                    return jsonify(error='Resolve the pending preview before changing chats',kind='conflict'),409
        if request.method=='POST':validate(request.path,request.get_json())
        scope=refs.scope();scope.__enter__();g.godot_native_scope=scope
        if request.path=='/api/settings/set' and request.method=='POST':refs.validate_settings(request.get_json())

    @app.after_request
    def note_native_navigation(response):
        if (session is not None and request.path in ('/chats/new','/chats/open','/chats/delete','/chats/model')
                and response.status_code<400):
            g.native_chat_changed=True
        return response

    @app.teardown_request
    def leave_native_scope(error):
        scope=g.pop('godot_native_scope',None)
        if scope:scope.__exit__(None,None,None)
        if session is not None and g.pop('native_chat_changed',False):
            # Release the native scope lock before taking the HTTP session lock.
            with session.lock:
                session.ticket=session.report_ticket=session.continuation_ticket=session.task=None
                gateway=getattr(session,'gateway',None)
                if gateway is not None:gateway.clear_read_batch()


def present_capabilities(response):
    if request.path in ('/chats/new','/chats/open') and g.get('browser_setup') and response.is_json:
        data=response.get_json()
        if data.get('error') or data.get('history_only'):
            data['browser_setup']=g.browser_setup
            response.set_data(current_app.json.dumps(data))
    if response.status_code==200 and request.path.startswith('/api/') and response.is_json:
        data=response.get_json()
        if isinstance(data,dict) and isinstance(data.get('dns'),dict):
            data['dns'].update(available=False)
            response.set_data(current_app.json.dumps(data))
    return response


SETTINGS=dict(provider=str,key=str,add_key=str,delete_key_index=int,clear_cooldowns=bool,
              model=str,base_url=str,make_default=bool,proxy=dict,catalog=dict,dns=dict)
FIELDS={'/api/settings/set':SETTINGS,'/api/test':dict(provider=str,model=str),
        '/api/models/refresh':dict(provider=str,free_only=bool),'/api/models/scan':dict(force=bool),
        '/chats/new':dict(kind=str,site_id=str,provider=str,model=str),'/chats/open':dict(id=str),
        '/chats/model':dict(provider=str,model=str),'/chats/rename':dict(id=str,title=str),
        '/chats/delete':dict(id=str,return_to_list=bool)}


def _check(body, fields, closed=False):
    if closed and body.keys()-fields.keys():raise AppError('invalid_input','Неизвестное поле запроса.')
    for key,kind in fields.items():
        if key not in body:continue
        value=body[key]
        if type(value) is not kind or (kind is str and ('\0' in value or len(value)>16384)):
            raise AppError('invalid_input','Недопустимое значение поля '+key+'.')


def validate(path, body):
    if path not in FIELDS:return
    data={k:v for k,v in body.items() if k not in ('project_root','user_data_dir')}
    _check(data,FIELDS[path],closed=path.startswith('/api/'))
    if path=='/chats/new' and data.get('kind','site') not in ('site','api'):
        raise AppError('invalid_input','Тип чата должен быть site или api.')
    if path!='/api/settings/set':return
    if data.keys()-{'proxy','catalog','dns','provider'} and not data.get('provider','').strip():
        raise AppError('invalid_input','Для настроек провайдера укажите provider.')
    if len(data.keys() & {'key','add_key','delete_key_index'})>1:
        raise AppError('invalid_input','Выберите одну операцию со списком ключей.')
    proxy=data.get('proxy',{})
    _check(proxy,dict(enabled=bool,host=str,port=int,user=str,password=str),closed=True)
    if not 0<=proxy.get('port',0)<=65535:raise AppError('invalid_input','Недопустимый порт прокси.')
    _check(data.get('catalog',{}),dict(enabled=bool),closed=True)
    if 'dns' in data:
        _check(data['dns'],dict(enabled=bool,url=str),closed=True)
        raise AppError('unavailable','DNS-over-HTTPS недоступен в этой сборке. Настройки не изменены.')
