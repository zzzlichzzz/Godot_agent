"""Stable cache identity is scoped by project/policy; snapshot bytes stay ephemeral."""
from pathlib import Path

import pytest

from python.kernel.errors import AppError


def test_stable_read_identity_preserves_policy_and_removes_all_snapshot_bytes(tmp_path):
    from python.substrate.fs.project_view import project_view
    project = tmp_path / 'project'
    project.mkdir()
    addon = project / 'addons' / 'godot_agent'
    addon.mkdir(parents=True)
    (addon / 'private.gd').write_text('agent implementation')
    (project / 'addons' / 'other.gd').write_text('other addon')
    hidden = project / '.godot'
    hidden.mkdir()
    (hidden / 'secret.gd').write_text('generated')
    script = project / 'main.gd'
    script.write_text('extends Node\n')
    options = dict(indexed=True, stable_index=True, suffixes={'.gd'})
    with project_view(project, addon, **options) as first:
        assert (Path(first) / 'main.gd').read_text() == 'extends Node\n'
        assert not (Path(first) / 'addons').exists()
        assert not (Path(first) / '.godot').exists()
    assert not Path(first).exists()
    script.write_text('extends Node2D\n')
    with project_view(project, addon, **options) as second:
        assert second == first
        assert (Path(second) / 'main.gd').read_text() == 'extends Node2D\n'
    with pytest.raises(RuntimeError):
        with project_view(project, addon, allow_addons=True, **options) as broader:
            assert broader != first
            assert (Path(broader) / 'addons' / 'other.gd').exists()
            assert not (Path(broader) / 'addons' / 'godot_agent').exists()
            raise RuntimeError('interrupted read')
    assert not Path(broader).exists()
    with project_view(project, addon, indexed=True, suffixes={'.gd'}) as content_a:
        pass
    script.write_text('extends Control\n')
    with project_view(project, addon, indexed=True, suffixes={'.gd'}) as content_b:
        assert content_b != content_a, 'other consumers retain content-addressed snapshots'
    with project_view(project, addon, indexed=True, stable_index=True, suffixes={'.txt'}) as other_suffixes:
        assert other_suffixes != first
    other_project = tmp_path / 'other'
    other_project.mkdir()
    (other_project / 'main.gd').write_text(script.read_text())
    with project_view(other_project, other_project / 'addons' / 'godot_agent', **options) as other_root:
        assert other_root != first
    for path in (first, second, broader, content_a, content_b):
        assert not Path(path).exists()
    with pytest.raises(AppError):
        with project_view(project, addon, stable_index=True):
            pytest.fail('stable read identity without an index must be refused')
    assert script.read_text() == 'extends Control\n'
