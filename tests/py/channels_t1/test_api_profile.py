"""The native API's process globals must follow the innermost active project."""
import os
from pathlib import Path

import pytest

from python.runtime.http_services import NativeServerReferences
from tests.py.runtime_import_scope import runtime_import_scope


@pytest.mark.parametrize('inherited', [True, False])
def test_nested_projects_restore_even_when_cleanup_raises(tmp_path, monkeypatch, inherited):
    with runtime_import_scope():
        def project(name):
            root = tmp_path / name
            root.mkdir()
            return NativeServerReferences(root, tmp_path / (name + '-profile')).activate()
        first, second = project('one'), project('two')
        from python.substrate.llm.api import api_keys as api, providers
        from python.substrate.llm.parsers import parser_base
        from python.substrate.context.librarian_read import _LOCK
        if inherited:
            monkeypatch.setenv(api.ENV_CONFIG_DIR, str(tmp_path / 'prior'))
        else:
            monkeypatch.delenv(api.ENV_CONFIG_DIR, raising=False)

        def capture():
            return (os.getenv(api.ENV_CONFIG_DIR), api._cfg_cache, api._secrets_cache,
                    api._dirs_ready, api._session_spent, providers.PROVIDERS,
                    providers._records_cache, parser_base._save_corpus_sample)

        def restored(state):
            current = capture()
            assert current[0] == state[0]
            assert all(x is y for x, y in zip(state[1:], current[1:]))

        def fail():
            raise RuntimeError('cleanup')

        before = capture()
        with first.scope():
            assert _LOCK._is_owned()
            assert Path(os.environ[api.ENV_CONFIG_DIR]) == Path(first.user_data) / 'api_config'
            api._session_spent['one'] = 7
            outer = capture()
            with monkeypatch.context() as patch:
                patch.setattr(second.state, 'clear_request_activity', fail)
                with pytest.raises(RuntimeError, match='cleanup'):
                    with second.scope():
                        assert Path(os.environ[api.ENV_CONFIG_DIR]) == Path(second.user_data) / 'api_config'
                        assert all(x is not y for x, y in zip(outer[1:7], capture()[1:7]))
                        assert api._session_spent == {}
                        api._session_spent['two'] = 3
            restored(outer)
            assert api._session_spent == {'one': 7}
        restored(before)
        with pytest.raises(KeyboardInterrupt):
            with second.scope():
                assert api._session_spent == {'two': 3}
                raise KeyboardInterrupt
        restored(before)
