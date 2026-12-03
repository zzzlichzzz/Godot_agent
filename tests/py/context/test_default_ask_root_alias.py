"""Exercise the original strict ask with a genuine aliased materialization root."""
from contextlib import contextmanager, ExitStack
from importlib import import_module
import json
import os
import tempfile
from unittest.mock import patch

import pytest

from tests.path_links import create_directory_link, remove_directory_link
from tests.py.context.test_default_ask_diagnostics import public_composition


@pytest.mark.parametrize('legacy_cache_fault', [False, True])
def test_genuine_default_ask_through_real_view_root_alias(tmp_path, legacy_cache_fault):
    reference = import_module('python.modules.context.ask.tests.test_public')
    target, alias = tmp_path / 'view target directory', tmp_path / 'view alias'
    target.mkdir()
    create_directory_link(target, alias)
    try:
        assert os.path.samefile(target, alias)
        with public_composition(tmp_path / 'source') as public:
            view = import_module('python.substrate.fs.project_view')
            assert view.project_view.__wrapped__.__globals__ is vars(view)
            lib = public[1]['lib']
            tools = import_module(lib.search_project_text.__module__)
            assert tools.search_project_text is lib.search_project_text
            assert tools.search_project_text.__globals__ is vars(tools)
            factory = tempfile.TemporaryDirectory
            created, traces = [], []
            capture = reference.capture_default_ask
            initialize = tools._ScanPolicyContext.__init__

            def aliased_directory(*args, **kwargs):
                assert 'dir' not in kwargs
                directory = factory(*args, dir=str(alias), **kwargs)
                created.append(directory)
                assert os.path.samefile(directory.name, os.path.realpath(directory.name))
                return directory

            @contextmanager
            def keep_genuine_trace(*args, **kwargs):
                with capture(*args, **kwargs) as trace:
                    traces.append(trace)
                    yield trace

            def legacy_seed(context, *args, **kwargs):
                """Explicit old-cache fault; genuine filesystem/policy stays intact."""
                initialize(context, *args, **kwargs)
                context._rel_dirs = {context.root_identity: ''}

            with ExitStack() as stack:
                stack.enter_context(patch.object(view, 'TemporaryDirectory', aliased_directory))
                stack.enter_context(patch.object(view, '_index_base', None))
                stack.enter_context(patch.object(reference, 'capture_default_ask', keep_genuine_trace))
                if legacy_cache_fault:
                    stack.enter_context(patch.object(tools._ScanPolicyContext, '__init__', legacy_seed))
                try:
                    if legacy_cache_fault:
                        with pytest.raises(AssertionError) as failure:
                            reference.test_real_default_composition_registers_ask_and_returns_map_fragments(public)
                        evidence, _end = json.JSONDecoder().raw_decode(str(failure.value))
                        assert evidence['answer']['ok'] is True
                        assert 'MAP (most relevant files, best first):' in evidence['answer']['result']
                        assert 'FRAGMENTS (verbatim matches):' not in evidence['answer']['result']
                    else:
                        reference.test_real_default_composition_registers_ask_and_returns_map_fragments(public)
                    assert len(traces) == 1
                    searches = [call for call in traces[0]['calls'] if call['port'] == 'search']
                    assert searches and all(str(alias) in call['root'] for call in searches)
                    if legacy_cache_fault:
                        assert all(call['rows'] == 0 for call in searches)
                        assert any(call['port'] == 'scan_filter' and call['files_after'] == 0
                                   for call in traces[0]['calls'])
                    else:
                        assert any(call['rows'] > 0 for call in searches)
                        assert any(call['port'] == 'fragments' and call['lines'] > 0
                                   for call in traces[0]['calls'])
                    assert created and any('godot-agent-index-' in item.name for item in created)
                finally:
                    for directory in reversed(created):
                        directory.cleanup()
    finally:
        remove_directory_link(alias)
