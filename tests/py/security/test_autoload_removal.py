"""Only the explicitly named registrations may disappear from project.godot."""
import pytest

from python.kernel.errors import AppError
from python.substrate.engine.overlay_autoloads import AutoloadRemoval
from tests.py.security.test_t1_overlay_security import fixture


LINE = b'BetterTerrain="*res://addons/better-terrain/BetterTerrain.gd"\r\n'
SOURCE = (b'config_version=5\r\n\r\n[autoload]\r\n; keep\r\n' + LINE +
          b'Other="*res://other.gd"\r\n[editor_plugins]\r\nenabled=PackedStringArray("res://addons/x/plugin.cfg")\r\n')
ACTION = dict(action='edit_project_settings', operations=[dict(op='remove_autoload', name='BetterTerrain')])


def test_only_selected_key_is_projected_and_native_result_is_required():
    removal = AutoloadRemoval.capture(SOURCE, ACTION)
    assert removal.names == ('BetterTerrain',)
    assert removal.after == SOURCE.replace(LINE, b'')
    with pytest.raises(AppError, match='Godot'):
        removal.verify({'effective_operation_count': 0}, {'already_satisfied': True})
    missing = AutoloadRemoval.capture(removal.after, ACTION)
    assert not missing.names and missing.after == removal.after
    missing.verify({'effective_operation_count': 0}, {'already_satisfied': True})
    with pytest.raises(AppError, match='Godot'):
        missing.verify({'effective_operation_count': 0}, {'already_satisfied': False})


@pytest.mark.parametrize('extra', [LINE, b'[autoload]\n', b'Bad=not_a_path\n', b'[autoload ]\n'])
def test_ambiguous_removal_never_starts_editor(tmp_path, extra):
    adapter, project, calls = fixture(tmp_path)
    (project / 'project.godot').write_bytes(SOURCE.replace(LINE, LINE + extra))
    with pytest.raises(AppError) as error:
        adapter.prepare(ACTION)
    assert error.value.kind == 'denied' and not calls


def test_mixed_settings_keep_normal_isolation(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    (project / 'project.godot').write_bytes(SOURCE)
    action = dict(ACTION, operations=ACTION['operations'] + [dict(op='add_input_action', name='Jump')])
    with pytest.raises(AppError) as error:
        adapter.prepare(action)
    assert error.value.kind == 'denied' and not calls
