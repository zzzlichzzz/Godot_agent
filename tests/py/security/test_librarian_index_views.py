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


def test_csharp_supplement_is_limited_to_the_current_authorized_read(tmp_path):
    from types import SimpleNamespace
    from python.substrate.context.librarian_index import SupplementalScripts
    from python.substrate.fs.project_view import project_view
    project = tmp_path / 'project'
    addon = project / 'addons' / 'godot_agent'
    addon.mkdir(parents=True)
    for rel in ('addons/godot_agent/Own.cs', 'addons/Other.cs', '.hidden.cs', 'A.cs', 'Z.cs'):
        (project / rel).write_bytes(b'class Sample {}')
    scripts = SupplementalScripts(SimpleNamespace(SKIP_DIRS=set(), MAX_FILES=4), None)
    (project / 'B.cs').write_bytes(b' ' * (scripts.max_bytes + 1))
    (project / 'C.cs').write_bytes(b'\xff')
    (project / 'D.cs').write_bytes(b'\x00')
    options = dict(indexed=True, stable_index=True, suffixes={'.gd'})
    with project_view(project, addon, **options) as plain:
        assert not list(Path(plain).rglob('*.cs'))
    digests = {}
    with project_view(project, addon, supplement=scripts, snapshot_digests=digests, **options) as view:
        assert view == plain and not list(Path(view).rglob('*.cs'))
        assert digests == {}
        assert scripts.incomplete and scripts.files[1] == ('B.cs', None)
        assert list(scripts.scripts(4)) == [('A.cs', 'class Sample {}'), ('B.cs', None), ('C.cs', None), ('D.cs', None)]
    assert not Path(view).exists()
    with pytest.raises(AppError):
        with project_view(project, addon, action={'action': 'patch_file'}, supplement=scripts):
            pytest.fail('write preparation must not accept supplemental script reads')


def test_digests_are_scoped_to_one_stable_read(tmp_path):
    from hashlib import sha256
    from python.substrate.fs.project_view import project_view
    project = tmp_path / 'project'
    addon = project / 'addons' / 'agent'
    addon.mkdir(parents=True)
    (addon / 'private.gd').write_bytes(b'private')
    (project / 'secret.txt').write_bytes(b'filtered')
    (project / 'main.gd').write_bytes(b'public')
    digests = {}
    options = dict(indexed=True, suffixes={'.gd'}, snapshot_digests=digests)
    with pytest.raises(AppError, match='отпечатков'):
        with project_view(project, addon, **options):
            pytest.fail('ordinary views must not export index digests')
    with project_view(project, addon, stable_index=True, **options):
        assert digests == {'main.gd': sha256(b'public').digest()}
    with pytest.raises(AppError, match='отпечатков'):
        with project_view(project, addon, stable_index=True, **options):
            pytest.fail('a stale digest must not enter a new snapshot')


def test_ask_materializes_only_parents_of_indexed_files(tmp_path, monkeypatch):
    from python.substrate.fs.project_view import project_view
    project = tmp_path / 'game'
    for rel in ('assets/empty', 'scripts/group', 'code', 'addons/agent', 'scripts/group/empty'):
        (project / rel).mkdir(parents=True)
    for rel in ('assets/icon.bin', 'scripts/group/a.gd', 'scripts/group/b.gd', 'project.godot',
                'code/Caller.cs', 'addons/agent/hidden.gd'):
        (project / rel).write_bytes(b'example')
    addon = project / 'addons/agent'
    options = dict(indexed=True, stable_index=True, suffixes={'.gd', '.godot'})
    with project_view(project, addon, **options) as full:
        assert (Path(full) / 'assets/empty').is_dir()
        assert (Path(full) / 'scripts/group/empty').is_dir()
    original = Path.mkdir
    created = []

    def mkdir(dest, *args, **kwargs):
        for parent in (dest, *dest.parents):
            if parent.name.startswith('godot-agent-view-'):
                created.append(dest.relative_to(parent).as_posix())
                break
        return original(dest, *args, **kwargs)

    monkeypatch.setattr(Path, 'mkdir', mkdir)
    digests = {}
    with pytest.raises(RuntimeError, match='interrupted'):
        with project_view(project, addon, snapshot_digests=digests, **options) as view:
            assert set(digests) == {'scripts/group/a.gd', 'scripts/group/b.gd', 'project.godot'}
            assert {p.relative_to(view).as_posix() for p in Path(view).rglob('*')} == {
                'scripts', 'scripts/group', *digests}
            assert created == ['scripts', 'scripts/group']
            raise RuntimeError('interrupted')
    assert not Path(view).exists()


def test_ask_reuses_the_fresh_index_view_for_search_and_metadata(tmp_path, monkeypatch):
    from hashlib import sha256
    from tests.py.context.ask_composition import isolated_activation

    with isolated_activation():
        from python.substrate.llm import runtime_bindings
        runtime_bindings.register()
        from python.substrate.context import ml_project_index as index
        from python.substrate.context.librarian_index import refresh

        project = tmp_path / 'project'
        project.mkdir()
        source = project / 'main.gd'
        source.write_text('class_name ReadViewProof\nfunc public_symbol():\n\treturn 1\n')
        root = str(project)
        index.build_index(root)
        expected_hits = index.search(root, 'public_symbol')
        expected_meta = index.index_meta(root)
        _state, current = refresh(root, {}, {'main.gd': sha256(source.read_bytes()).digest()},
                                  with_index=True)
        assert index.is_current_index_view(current, root)

        checks = []
        original = index.can_read_project_path

        def tracked(path, project_root, *args, **kwargs):
            checks.append((path, project_root))
            return original(path, project_root, *args, **kwargs)

        monkeypatch.setattr(index, 'can_read_project_path', tracked)
        hits, metadata = index.search_with_meta(root, 'public_symbol', index_data=current)
        assert hits == expected_hits
        assert metadata == expected_meta
        assert checks == [], 'a view checked by refresh must not be reclassified for search/meta'

        untrusted = dict(current)
        untrusted['files'] = list(current['files']) + [
            {'path': '../outside/private.gd', 'symbols': ['func:public_symbol']}]
        hits, metadata = index.search_with_meta(root, 'public_symbol', index_data=untrusted)
        assert hits == expected_hits
        assert metadata == expected_meta
        assert checks and all(path == 'main.gd' for path, _root in checks)


def test_symbol_card_reuses_only_the_currently_filtered_semantic_snapshot(tmp_path, monkeypatch):
    from tests.py.context.ask_composition import isolated_activation

    with isolated_activation():
        from python.substrate.llm import runtime_bindings
        runtime_bindings.register()
        from python.substrate.context import librarian, ml_project_index as index

        project = tmp_path / 'project'
        project.mkdir()
        (project / 'main.gd').write_text(
            'class_name ReadViewProof\nfunc public_symbol():\n\treturn 1\n')
        root = str(project)
        index.build_index(root)
        checks = []
        original = index.can_read_project_path

        def tracked(path, project_root, *args, **kwargs):
            checks.append(path)
            return original(path, project_root, *args, **kwargs)

        monkeypatch.setattr(index, 'can_read_project_path', tracked)
        card = librarian._symbol_card(root, 'public_symbol')
        assert any('public_symbol' in line for line in card)
        assert checks == ['main.gd'], 'the filtered snapshot supplies the path check for the card'

        raw_snapshot = {'files': [{'path': '../outside/private.gd', 'semantic': {
            'declarations': [{'id': 'decl-1', 'name': 'public_symbol', 'kind': 'function',
                              'owner': 'script', 'line': 1, 'start': 0}],
            'references': []}}], 'complete': True}
        policy_checks = []

        def deny(path, project_root, **kwargs):
            policy_checks.append(path)
            return False

        monkeypatch.setattr(index, 'semantic_snapshot', lambda _root: raw_snapshot)
        monkeypatch.setattr(librarian, 'can_read_project_path', deny)
        assert librarian._symbol_card(root, 'public_symbol') == []
        assert policy_checks == ['../outside/private.gd']
