"""Scope the process-global native API state to one profile under the native lock."""
from contextlib import contextmanager
import os

from python.substrate.context.librarian_read import _LOCK


class ApiProfile:
    def __init__(self, *, spent=None):
        self.cache = ({'key': False, 'value': None}, {'list': None}, {},
                      {} if spent is None else spent)

    @contextmanager
    def scope(self, api, config_dir):
        with _LOCK:
            env = api.ENV_CONFIG_DIR
            original = os.environ.get(env)
            previous = _cache(api)
            os.environ[env] = str(config_dir)
            try:
                _install(api, self.cache)
                yield
            finally:
                self.cache = _cache(api)
                _install(api, previous)
                if original is None:
                    os.environ.pop(env, None)
                else:
                    os.environ[env] = original


def _cache(api):
    return api._cfg_cache, api._secrets_cache, api._dirs_ready, api._session_spent


def _install(api, state):
    api._cfg_cache, api._secrets_cache, api._dirs_ready, api._session_spent = state
