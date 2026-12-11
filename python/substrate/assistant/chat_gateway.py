"""D70 lazy pinned API/parser adapter; all persistent state is profile-owned."""
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import logging
import os
from pathlib import Path
import stat

from python.kernel.errors import AppError
from python.substrate.context.librarian_read import _LOCK, _contains


_CONFIG_MAX_BYTES = 1024 * 1024


def _selection(defaults, model_for, provider=None, model=None):
    pid = provider or defaults.get('provider') or ''
    return pid, model or defaults.get('model') or model_for(pid)


def _configuration(provider, model):
    if not isinstance(provider, str) or not isinstance(model, str):
        return 'unavailable'
    if not provider.strip():
        return 'missing_provider'
    return 'configured' if model.strip() else 'missing_model'


def _fields(value):
    return value if isinstance(value, dict) else {}


class ChatGateway:
    def __init__(self, project_root, state_dir, addon_dir):
        self.project_root = Path(project_root).absolute()
        self.state_dir = Path(state_dir).absolute()
        self.addon_dir = Path(addon_dir).absolute()
        key = hashlib.sha256(str(self.project_root).encode('utf-8')).hexdigest()
        self.storage_base = self.state_dir/'assistant_chat'/key
        self.config_dir = self.state_dir/'api_config'
        self._record = None
        self._spent = {}

    def _guard_storage(self, *, scan=True):
        profile = os.path.normcase(os.path.realpath(self.state_dir))
        forbidden = [os.path.normcase(os.path.realpath(p)) for p in
                     (self.project_root, self.addon_dir)]
        paths = [self.state_dir, self.config_dir, self.storage_base,
                 self.config_dir/'api_keys.json', self.config_dir/'api_keys.json.tmp',
                 self.config_dir/'models_cache.json', self.config_dir/'catalog.json',
                 self.storage_base/'chats.json', self.storage_base/'api_history']
        inherited = os.environ.get('GODOT_AGENT_CONFIG_DIR')
        if inherited and any(_contains(root, os.path.normcase(os.path.realpath(inherited))) for root in forbidden):
            raise AppError('denied', 'хранилище ключей не может находиться в проекте')
        for base in (self.config_dir, self.storage_base) if scan else ():
            if base.is_dir():
                for directory, folders, files in os.walk(base, followlinks=False):
                    paths.extend(Path(directory)/name for name in (*folders, *files))
        for path in paths:
            actual = os.path.normcase(os.path.realpath(path))
            if not _contains(profile, actual) or any(_contains(root, actual) for root in forbidden):
                raise AppError('denied', 'хранилище chat должно быть внутри профиля и вне проекта')

    def configuration_status(self):
        """Check the active selection without creating a profile, chat, or request."""
        with _LOCK:
            try:
                self._guard_storage(scan=False)
                if self._record is not None:
                    return _configuration(self._record.get('provider', ''), self._record.get('model', ''))
                path = self.config_dir/'api_keys.json'
                info = path.lstat()
                if (not stat.S_ISREG(info.st_mode)
                        or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                        or info.st_size > _CONFIG_MAX_BYTES):
                    return 'unavailable'
                with path.open('rb') as file:
                    raw = file.read(_CONFIG_MAX_BYTES + 1)
                if len(raw) > _CONFIG_MAX_BYTES:
                    return 'unavailable'
                data = json.loads(raw.decode('utf-8'))
                if not isinstance(data, dict):
                    return 'unavailable'
                providers = _fields(data.get('providers'))
                return _configuration(*_selection(_fields(data.get('defaults')),
                    lambda pid: _fields(providers.get(str(pid))).get('model') or ''))
            except FileNotFoundError:
                return 'missing_provider'
            except (AppError, OSError, ValueError, RecursionError):
                return 'unavailable'

    def system_prompt(self, *, tree='', architecture='', godot_version='4'):
        from python.substrate.llm.api import agent_prompts
        return agent_prompts.PRIMING_TEMPLATE.replace('{godot_version}', godot_version).replace(
            '{architecture}', architecture).replace('{tree}', tree)

    def _new_title(self, store, prompt):
        return store.title_from_prompt(prompt)

    def send(self, prompt, *, system_text=None, provider=None, model=None, max_chars=200000, cancel_cb=None):
        if not self.project_root.is_dir():
            raise AppError('not_found', 'корень проекта не найден')
        self._guard_storage()
        with _LOCK:
            from python.substrate.llm import runtime_bindings
            runtime_bindings.register()
            from python.substrate.llm.backends.api_backend import ApiBackend
            from python.substrate.llm.api import api_keys, chat_store
            from python.substrate.llm.parsers import parser_base
            previous_env = os.environ.get(api_keys.ENV_CONFIG_DIR)
            previous = (api_keys._cfg_cache, api_keys._secrets_cache,
                        api_keys._dirs_ready, api_keys._session_spent,
                        parser_base._save_corpus_sample)
            log = StringIO()
            try:
                os.environ[api_keys.ENV_CONFIG_DIR] = str(self.config_dir)
                api_keys._cfg_cache = {'key': False, 'value': None}
                api_keys._secrets_cache = {'list': None}
                api_keys._dirs_ready = {}
                api_keys._session_spent = self._spent
                parser_base._save_corpus_sample = lambda _raw, _error: None
                self._guard_storage()
                with redirect_stdout(log):
                    defaults = api_keys.get_defaults()
                    if self._record is None:
                        pid, pinned_model = _selection(defaults, api_keys.get_model, provider, model)
                        record = chat_store.create_chat(str(self.storage_base), title=self._new_title(chat_store, prompt))
                        self._record = chat_store.update_chat(str(self.storage_base), record['id'],
                                                             provider=pid, model=pinned_model)
                    fixed = system_text if system_text is not None else self.system_prompt()
                    backend = ApiBackend(self._record, str(self.storage_base), system_text_provider=lambda: fixed)
                    from python.substrate.llm.parsers.response_safety import api_reply, guarded_parser
                    with guarded_parser(parser_base):
                        reply = backend.send(prompt, cancel_cb=cancel_cb) if cancel_cb is not None else backend.send(prompt)
                        value = api_reply(parser_base, reply, max_chars)
                    return self._redact(value, api_keys.redact)
            finally:
                try:
                    logging.getLogger('godot_agent.chat').info(api_keys.redact(log.getvalue()))
                finally:
                    (api_keys._cfg_cache, api_keys._secrets_cache, api_keys._dirs_ready,
                     api_keys._session_spent, parser_base._save_corpus_sample) = previous
                    if previous_env is None:
                        os.environ.pop(api_keys.ENV_CONFIG_DIR, None)
                    else:
                        os.environ[api_keys.ENV_CONFIG_DIR] = previous_env

    @staticmethod
    def _redact(value, redact):
        """Preserve model JSON without a call frame per nesting level."""
        result = [None]
        pending = [(result, 0, value)]
        while pending:
            parent, key, item = pending.pop()
            if isinstance(item, str):
                parent[key] = redact(item)
            elif isinstance(item, dict):
                clean = {}
                parent[key] = clean
                pending.extend((clean, name, child) for name, child in reversed(tuple(item.items())))
            elif isinstance(item, list):
                clean = [None] * len(item)
                parent[key] = clean
                pending.extend((clean, index, item[index]) for index in range(len(item) - 1, -1, -1))
            else:
                parent[key] = item
        return result[0]
