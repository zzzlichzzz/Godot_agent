"""The split domain and disk adapter must share architecture-map policy."""
import copy
import json


def test_split_and_substrate_architecture_policies_match(tmp_path):
    from python.formats import architecture_map
    from python.modules.editing.split_py.domain import arch as split_arch
    from python.substrate.editing import arch_map as substrate_arch

    data = {
        'core_dir': r'/python\godot_tools/',
        'limits': {
            'line_warn': '120',
            'line_max': 90,
            'line_exts': ['.PY', 'bad', '.GD'],
            'line_exempt_roles': ['generated', ''],
        },
        'zones': [
            {'glob': 'src/*.py', 'check_names': False},
            {'glob': '**/raw?.gd', 'check_names': False},
            {'glob': 'src/**/*.py', 'check_names': True},
        ],
    }
    addon = tmp_path / 'addon'
    docs = addon / 'docs'
    docs.mkdir(parents=True)
    (docs / 'architecture_map.json').write_text(json.dumps(data), encoding='utf-8')

    split_map = architecture_map.load_map(copy.deepcopy(data))
    disk_map = substrate_arch.load_map(str(addon))

    for name in ('zone_for', 'core_dir_of', 'line_policy', 'count_lines',
                 'name_checks_enabled'):
        owner = getattr(architecture_map, name)
        assert getattr(split_arch, name) is owner
        assert getattr(substrate_arch, name) is owner

    assert split_arch.core_dir_of(split_map) == 'python/godot_tools/'
    assert substrate_arch.core_dir_of(disk_map) == split_arch.core_dir_of(split_map)
    assert split_arch.line_policy(split_map) == {
        'warn': 120, 'max': 120, 'exts': ['.py', '.gd'],
        'exempt_roles': ['generated'],
    }
    assert substrate_arch.line_policy(disk_map) == split_arch.line_policy(split_map)
    assert split_arch.line_policy(None) == {
        'warn': 1500, 'max': 2000, 'exts': ['.py', '.gd'],
        'exempt_roles': ['workflow', 'generated', 'tasks', 'reports'],
    }
    assert substrate_arch.line_policy(None) == split_arch.line_policy(None)

    for rel_path in ('/src/main.py', r'src\nested\main.py', 'other/raw1.gd', 'none.txt'):
        assert substrate_arch.zone_for(disk_map, rel_path) == architecture_map.zone_for(split_map, rel_path)
        assert substrate_arch.name_checks_enabled(disk_map, rel_path) == split_arch.name_checks_enabled(split_map, rel_path)

    for text in ('', None, 'one\r\ntwo\n', 123):
        assert substrate_arch.count_lines(text) == split_arch.count_lines(text)
