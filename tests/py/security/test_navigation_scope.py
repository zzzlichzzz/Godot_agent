"""Both forms of the tree root and filtered searches respect the same boundaries."""
import pytest

from python.runtime.bootstrap import build_agent
from tests.path_links import create_directory_link, remove_directory_link


def test_project_paths_cannot_reach_hidden_or_external_targets(tmp_path):
    game = tmp_path / 'project'
    game.mkdir()
    (game / 'project.godot').write_bytes(b'config_version=5\n')
    (game / 'safe').mkdir()
    agent = build_agent(game, 'test', state_dir=tmp_path / 'state')
    for index, target in enumerate((tmp_path / 'outside', game / 'addons/other', game / '.agent_history')):
        target.mkdir(parents=True)
        (target / 'private.gd').write_bytes(b'# DATA')
        alias = game / ('alias%d' % index)
        create_directory_link(target, alias)
        try:
            for prefix in ('', 'res://', 'res//'):
                for suffix in ('../outside', 'safe/../safe', 'addons/other', '.agent_history', alias.name):
                    result = agent.call('tree', {'subdir': prefix + suffix})
                    assert not result['ok'] and result['kind'] == 'denied' and 'private.gd' not in str(result)
                for suffix in ('/outside', '\\\\host\\dir', 'A:/absolute', 'file:///tmp', 'user://x', 'bad\0name'):
                    assert agent.call('tree', {'subdir': prefix + suffix})['kind'] == 'invalid_input'
            for prefixes in ([], [alias.name], ['addons'], ['.agent_history']):
                results = agent.call('search', dict(query='DATA', include_rel_prefixes=prefixes, metrics=True))
                assert results['ok'] and results['result']['matches'] == []
                assert results['result']['metrics']['files_matched'] == 0
        finally:
            remove_directory_link(alias)
