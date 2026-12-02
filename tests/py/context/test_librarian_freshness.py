"""Production read snapshots must not turn every small edit into a full index build."""
import json
import os
from pathlib import Path
from unittest.mock import patch

from tests.py.context.ask_composition import isolated_activation


def test_public_ask_builds_once_and_refreshes_only_changed_files(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'project.godot').write_text('[application]\nconfig/name="Freshness"\n')
    alpha = project / 'alpha.gd'
    alpha.write_text('extends Node\nfunc sentinel_alpha():\n\treturn 1\n')
    (project / 'stable.gd').write_text('extends Node\nfunc sentinel_stable():\n\treturn 2\n')
    with isolated_activation():
        from python.runtime.bootstrap import default_ports, build_agent
        from python.substrate.llm import runtime_bindings
        runtime_bindings.register()
        from python.substrate.context import ml_project_index as index
        ports = default_ports(str(project), 'headless', str(tmp_path / 'state'))
        adapter = ports['librarian']
        agent = build_agent(str(project), profile='headless', state_dir=str(tmp_path / 'state'), ports=ports)
        answers = []
        with patch.object(index, 'build_index', wraps=index.build_index) as builds, \
                patch.object(index, '_build_entry', wraps=index._build_entry) as entries, \
                patch.object(index, 'update_entries', wraps=index.update_entries) as updates:
            def ask():
                result = agent.call('ask', {'query': 'sentinel'})
                assert result['ok'], result
                answers.append(str(result['result']))
                path = adapter.log_path.parent / index.INDEX_FILE
                data = json.loads(path.read_text('utf-8'))
                return {item['path']: item for item in data['files']}

            first = ask()
            assert {'alpha.gd', 'stable.gd'} <= first.keys()
            assert builds.call_count == 1
            entries.reset_mock()
            assert ask() == first
            assert builds.call_count == 1 and entries.call_count == 0

            added = project / 'new.gd'
            added.write_text('extends Node\nfunc sentinel_new():\n\treturn 3\n')
            assert 'new.gd' in ask()
            assert 'sentinel_new' in answers[-1]
            assert builds.call_count == 1, 'a new private snapshot must not invalidate the whole index'
            assert {call.args[1] for call in entries.call_args_list} == {'new.gd'}
            entries.reset_mock()

            # External editor: same size and mtime; freshness must use actual bytes.
            stamp = alpha.stat()
            alpha.write_text(alpha.read_text().replace('sentinel_alpha', 'sentinel_omega'))
            os.utime(alpha, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            assert 'sentinel_omega' in str(ask()['alpha.gd'])
            assert 'sentinel_omega' in answers[-1] and 'sentinel_alpha' not in answers[-1]
            semantic = json.loads((adapter.log_path.parent / index.SEMANTIC_INDEX_FILE).read_text('utf-8'))
            assert 'sentinel_omega' in str(semantic) and 'sentinel_alpha' not in str(semantic)
            assert builds.call_count == 1
            assert {call.args[1] for call in entries.call_args_list} == {'alpha.gd'}
            entries.reset_mock()

            moved = project / 'moved.gd'
            added.rename(moved)
            moved_index = ask()
            assert 'new.gd' not in moved_index and 'moved.gd' in moved_index
            assert {call.args[1] for call in entries.call_args_list} == {'moved.gd'}
            entries.reset_mock()
            moved.unlink()
            assert 'moved.gd' not in ask()
            assert builds.call_count == 1 and entries.call_count == 0
            assert updates.call_count >= 4
            # Keep the native periodic insurance rebuild, but reuse byte-identical entries.
            entries.reset_mock()
            with patch.object(index, 'STALE_SEC', 0):
                ask()
            assert entries.call_count == 0
            # Missing/corrupt persisted state must rebuild rather than serve stale facts.
            path = adapter.log_path.parent / index.INDEX_FILE
            path.write_text('broken', encoding='utf-8')
            assert 'alpha.gd' in ask()
            # Losing the volatile digest map must still remove deleted cached entries.
            adapter._index_state = {}
            alpha.unlink()
            assert 'alpha.gd' not in ask()
            assert 'sentinel_omega' not in answers[-1]
            from python.kernel.errors import AppError
            stable = project / 'stable.gd'
            stable.write_text(stable.read_text().replace('sentinel_stable', 'sentinel_latest'))
            with patch.object(index, 'update_entries', side_effect=AppError('unavailable', 'refresh failed')):
                refused = agent.call('ask', {'query': 'sentinel'})
                assert not refused['ok'], 'a failed refresh must not return a stale answer'
            assert not Path(adapter._index_state['root']).exists()
            assert 'sentinel_latest' in str(ask()['stable.gd'])
            assert 'sentinel_latest' in answers[-1] and 'sentinel_stable' not in answers[-1]
        assert not any(project.rglob('*index*.json'))
        assert not any('godot-agent-view' in str(path) for path in adapter.storage_base.rglob('*'))
