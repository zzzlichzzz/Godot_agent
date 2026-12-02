"""ADR-0107 excludes only reviewed, statically empty, non-executable plans."""
import importlib
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest

from python.runtime import module_loader
from tools import selfcheck


EXPECTED_PLANS = frozenset({
    'assistant.history', 'assistant.model_choice', 'assistant.routing',
    'code_intel.function_card', 'context.runtime_snapshot',
    'engine_kb.api_cache_refresh', 'engine_kb.engine_info',
    'project_ops.architecture', 'project_ops.settings_get', 'project_ops.settings_set',
    'verification.action_judge', 'verification.headless', 'verification.runtime_checks',
})


def test_explicit_plans_are_neither_active_manifests_nor_discovery_failures():
    paths = module_loader.module_paths()
    physical = {path.parent.parent.name + '.' + path.parent.name for path in paths}
    loaded, failed = module_loader.discover()
    assert failed == []
    assert EXPECTED_PLANS <= physical
    assert {item.spec.id for item in loaded} == physical - EXPECTED_PLANS
    assert len(loaded) >= 34


def test_plan_catalogue_is_closed_and_scaffolds_are_never_imported(monkeypatch):
    from python.runtime import module_plans
    assert frozenset(module_plans.PLANNED_MODULES) == EXPECTED_PLANS
    assert len(module_plans.PLANNED_MODULES) == len(EXPECTED_PLANS)
    original = importlib.import_module
    attempted = []

    def observed(name, *args, **kwargs):
        if any(name == 'python.modules.' + plan or
               name.startswith('python.modules.' + plan + '.') for plan in EXPECTED_PLANS):
            attempted.append(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(importlib, 'import_module', observed)
    loaded, failed = module_loader.discover()
    assert loaded and failed == []
    assert attempted == []


@pytest.mark.parametrize('module_id', sorted(EXPECTED_PLANS))
def test_explicit_check_of_a_plan_never_claims_implemented(module_id, monkeypatch):
    monkeypatch.delattr(selfcheck._catalogue, 'cache', raising=False)
    status, detail = selfcheck.check_module(module_id, selfcheck.module_dir(module_id))
    assert status == 'not_implemented', detail


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    from python.runtime import module_plans
    root = tmp_path / 'python/modules'
    folder = root / 'pending/scaffold'
    (folder / 'domain').mkdir(parents=True)
    for name in ('module.py', 'tools.py', 'app.py', 'domain/__init__.py'):
        (folder / name).write_text('"""Planned only."""\n# TODO\n', encoding='utf-8')
    monkeypatch.setattr(module_plans, 'MODULES_DIR', root)
    monkeypatch.setattr(module_plans, 'PLANNED_MODULES', ('pending.scaffold',))
    monkeypatch.setattr(module_loader, 'MODULES_DIR', root)
    monkeypatch.setattr(module_loader, 'ROOT', tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    return module_plans, root, folder


def test_pure_documentation_plan_is_inspected_without_import(catalog, monkeypatch):
    plans, root, _folder = catalog
    monkeypatch.setattr(importlib, 'import_module', lambda *_: pytest.fail('plan imported'))
    planned, failed = plans.inspect_plans(root)
    assert planned == {'pending.scaffold'} and failed == []
    assert module_loader.discover() == ([], [])
    with pytest.raises(RuntimeError, match='planned'):
        module_loader.load_one(root / 'pending/scaffold/module.py')


@pytest.mark.parametrize('filename', ['module.py', 'tools.py', 'app.py', 'domain/__init__.py'])
@pytest.mark.parametrize('code', [
    'MODULE = object()\n', 'TOOLS = []\n', 'import os\n',
    'def hidden():\n    return 1\n', 'class Hidden: pass\n',
    'raise AssertionError("must never execute")\n', 'def broken(:\n',
])
def test_a_plan_cannot_hide_code_or_broken_source(catalog, monkeypatch, filename, code):
    plans, root, folder = catalog
    (folder / filename).write_text(code, encoding='utf-8')
    monkeypatch.setattr(importlib, 'import_module', lambda *_: pytest.fail('invalid plan imported'))
    planned, failed = plans.inspect_plans(root)
    assert planned == set()
    assert len(failed) == 1 and failed[0]['module'] == 'pending.scaffold'
    loaded, rejected = module_loader.discover()
    assert loaded == [] and rejected == failed


def test_missing_manifest_and_unreadable_source_remain_failures(catalog, monkeypatch):
    plans, root, folder = catalog
    manifest = folder / 'module.py'
    manifest.unlink()
    assert plans.inspect_plans(root)[1]
    manifest.write_text('# planned\n', encoding='utf-8')
    original = Path.read_text

    def denied(path, *args, **kwargs):
        if path == manifest:
            raise PermissionError('source metadata denied')
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', denied)
    planned, failed = plans.inspect_plans(root)
    assert planned == set() and len(failed) == 1
    assert 'PermissionError' in failed[0]['reason']


@pytest.mark.parametrize('kind', ['symlink', 'junction'])
@pytest.mark.parametrize('target', ['catalog_root', 'area', 'folder', 'module.py'])
def test_reference_metadata_is_refused_before_traversal(catalog, monkeypatch, kind, target):
    plans, root, folder = catalog
    linked = {'catalog_root': root, 'area': folder.parent,
              'folder': folder, 'module.py': folder / 'module.py'}[target]
    original = plans.os.lstat
    mount = getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', 123456)
    monkeypatch.setattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', mount, raising=False)

    def metadata(path, *args, **kwargs):
        if Path(path) == linked:
            mode = stat.S_IFLNK if kind == 'symlink' else (stat.S_IFREG if target == 'module.py' else stat.S_IFDIR)
            return SimpleNamespace(st_mode=mode, st_reparse_tag=mount if kind == 'junction' else 0)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(plans.os, 'lstat', metadata)
    planned, failed = plans.inspect_plans(root)
    assert planned == set() and len(failed) == 1
    assert 'reference' in failed[0]['reason']


def test_bad_plan_is_quarantined_but_unrelated_active_failures_are_not_hidden(catalog, monkeypatch):
    _plans, root, folder = catalog
    (folder / 'app.py').write_text('raise AssertionError("do not import")\n', encoding='utf-8')
    for name in ('healthy', 'broken'):
        path = root / 'active' / name
        path.mkdir(parents=True)
        (path / 'module.py').write_text('# delegated to the loader probe\n', encoding='utf-8')
    visited = []

    def load(path):
        visited.append(path.parent.name)
        if path.parent.name == 'broken':
            raise ImportError('broken active module')
        assert path.parent.name == 'healthy', 'planned code reached import boundary'
        return 'healthy-loaded'

    monkeypatch.setattr(module_loader, 'load_one', load)
    loaded, failed = module_loader.discover()
    assert loaded == ['healthy-loaded']
    assert set(visited) == {'healthy', 'broken'}
    assert {item['module'] for item in failed} == {'pending.scaffold', 'active.broken'}
    assert any('broken active module' in item['reason'] for item in failed)


def test_unlisted_empty_manifest_still_requires_module(catalog, monkeypatch):
    _plans, root, _folder = catalog
    path = root / 'unlisted/empty/module.py'
    path.parent.mkdir(parents=True)
    path.write_text('# no declaration\n', encoding='utf-8')
    monkeypatch.setattr(importlib, 'import_module', lambda *_: SimpleNamespace())
    loaded, failed = module_loader.discover()
    assert loaded == [] and len(failed) == 1
    assert failed[0]['module'] == 'unlisted.empty'
    assert 'нет MODULE' in failed[0]['reason']


def test_other_module_tree_cannot_borrow_the_plan_exception(catalog, tmp_path, monkeypatch):
    _plans, _root, _folder = catalog
    other = tmp_path / 'foreign/modules'
    path = other / 'pending/scaffold/module.py'
    path.parent.mkdir(parents=True)
    path.write_text('# unlisted in this tree\n', encoding='utf-8')
    monkeypatch.setattr(importlib, 'import_module', lambda *_: SimpleNamespace())
    loaded, failed = module_loader.discover(other)
    assert loaded == [] and len(failed) == 1
    assert 'нет MODULE' in failed[0]['reason']


@pytest.mark.parametrize('invalid', [
    ('pending.scaffold', 'pending.scaffold'), ('../outside',),
    ('pending.scaffold', 1), ('z.last', 'a.first'),
])
def test_invalid_catalogue_fails_closed_before_import(catalog, monkeypatch, invalid):
    plans, _root, _folder = catalog
    monkeypatch.setattr(plans, 'PLANNED_MODULES', invalid)
    monkeypatch.setattr(importlib, 'import_module', lambda *_: pytest.fail('invalid catalogue imported code'))
    loaded, failed = module_loader.discover()
    assert loaded == [] and len(failed) == 1
    assert failed[0]['module'] == 'runtime.module_plans'
    assert 'catalogue' in failed[0]['reason']


def test_new_real_manifest_needs_no_central_activation_list(catalog, monkeypatch):
    from .test_module_composition import feature
    plans, root, _folder = catalog
    real = feature('fresh', 'fresh_tool')
    manifest = root / 'demo/fresh/module.py'
    manifest.parent.mkdir(parents=True)
    manifest.write_text('# module export supplied at the import boundary\n', encoding='utf-8')

    def imported(name):
        if name == 'python.modules.demo.fresh.module':
            return SimpleNamespace(MODULE=real.spec)
        assert name == 'python.modules.demo.fresh.tools'
        return SimpleNamespace(TOOLS=real.tools)

    monkeypatch.setattr(importlib, 'import_module', imported)
    loaded, failed = module_loader.discover()
    assert failed == [] and len(loaded) == 1
    assert loaded[0].spec is real.spec and loaded[0].tools == real.tools
    assert plans.PLANNED_MODULES == ('pending.scaffold',)


def test_plan_is_not_a_dependency_provider(tmp_path, monkeypatch):
    from .test_module_composition import agent, feature
    consumer = feature('consumer', 'consumer_tool', requires=('assistant.history',))
    healthy = feature('healthy', 'healthy_tool')
    composed = agent([consumer, healthy], monkeypatch, tmp_path)
    assert composed.disabled()['demo.consumer'] == 'dependency_unavailable: assistant.history'
    assert composed.call('consumer_tool', {})['kind'] == 'unavailable'
    assert composed.call('healthy_tool', {}) == {'ok': True, 'result': 'healthy'}
