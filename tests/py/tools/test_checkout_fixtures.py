"""Git cannot carry .git paths or empty directories from captured fixtures."""

import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tests.path_links import create_directory_link, remove_directory_link

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    'fixtures/corpus/scene_model/scene_deps/project/025-skip_git/.git/other.gd':
        (b'# "_on_button_pressed"\n', '5a8aff8d901222c86a766c5331a79188ae84a06cc22410fed5dd7822b7f653c0'),
    **{
        'fixtures/projects/corpus/editing/split_gd/skip_dirs/' + folder + '/ref.gd':
            (b'.ping() donor.gd\n', '2c23b0ea749c2853458e6b950d5bee24445b818194658cef27d75cc076584300')
        for folder in ('.git', '.venv', '__pycache__')
    },
    **{
        'fixtures/projects/corpus/editing/paths_preview/basic/' + folder + '/ref.gd':
            (b'# preload("res://assets/item.gd")\n', 'bab024a18f752ee5fe132eba1681ece63b728f63cc0f072569e01158c4c3f45b')
        for folder in ('.git', '__pycache__')
    },
    **{
        'fixtures/projects/corpus/editing/split_py/skip_dirs/' + folder + '/ref.py':
            (b'import donor\n', '098c9dbbbe083a072816ae566e5fbdf8136bf49cfbc5b9ef1409bc053d93b58f')
        for folder in ('.git', '.venv', '__pycache__')
    },
}
DIRECTORIES = (
    'fixtures/projects/corpus/editing/split_gd_plan/existing_module_dir/editor/part_one.gd',
    'fixtures/projects/corpus/editing/split_py/plan_occupied-directory/part.py',
)


def transport():
    return importlib.import_module('tools.checkout_fixtures')


def test_prepare_restores_exact_captured_bytes_and_empty_directories(tmp_path):
    owner = transport()
    owner.prepare(tmp_path)
    before = owner.fingerprint(tmp_path)
    for name, (raw, sha) in FILES.items():
        assert (tmp_path / name).read_bytes() == raw
        assert hashlib.sha256(raw).hexdigest() == sha
    for name in DIRECTORIES:
        assert (tmp_path / name).is_dir()
        assert list((tmp_path / name).iterdir()) == []
    owner.prepare(tmp_path)
    assert owner.fingerprint(tmp_path) == before


@pytest.mark.parametrize('module', ['paths_preview', 'split_gd', 'split_py'])
def test_transport_covers_every_untracked_input_of_frozen_editing_manifests(module):
    owner = transport()
    tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
                  .decode('utf-8').split('\0'))
    manifest = json.loads((ROOT / 'fixtures/corpus/editing' / module / 'manifest.json').read_bytes())
    omitted = {'fixtures/projects/' + name: fact for name, fact in manifest['inputs'].items()
               if 'fixtures/projects/' + name not in tracked}
    assert omitted, 'regression must exercise captured inputs absent from Git'
    for name, fact in omitted.items():
        raw, sha = owner.FILES[name]
        assert {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()} == fact
        assert sha == fact['sha256']


@pytest.mark.parametrize('kind', ['wrong_bytes', 'wrong_type', 'nonempty_directory'])
def test_prepare_refuses_conflicts_before_creating_any_missing_inputs(tmp_path, kind):
    owner = transport()
    first = tmp_path / next(iter(FILES))
    last = tmp_path / (DIRECTORIES[-1] if kind == 'nonempty_directory' else list(FILES)[-1])
    last.parent.mkdir(parents=True)
    if kind == 'wrong_type':
        last.mkdir()
    elif kind == 'nonempty_directory':
        last.mkdir()
        (last / 'keep.txt').write_bytes(b'keep')
    else:
        last.write_bytes(b'not the captured bytes')
    with pytest.raises(ValueError):
        owner.prepare(tmp_path)
    assert not first.exists()
    if kind == 'wrong_bytes':
        assert last.read_bytes() == b'not the captured bytes'
    else:
        assert last.is_dir()


def test_prepare_does_not_follow_real_directory_links(tmp_path):
    owner = transport()
    root, outside = tmp_path / 'checkout', tmp_path / 'outside'
    root.mkdir()
    outside.mkdir()
    link = root / 'fixtures'
    create_directory_link(outside, link)
    try:
        with pytest.raises(ValueError):
            owner.prepare(root)
        assert list(outside.iterdir()) == []
    finally:
        remove_directory_link(link)


@pytest.mark.parametrize('change', ['bytes', 'missing', 'directory_contents'])
def test_fingerprint_includes_ignored_bytes_and_required_topology(tmp_path, change):
    owner = transport()
    owner.prepare(tmp_path)
    before = owner.fingerprint(tmp_path)
    path = tmp_path / next(iter(FILES))
    if change == 'bytes':
        path.write_bytes(b'corrupt')
    elif change == 'missing':
        path.unlink()
    else:
        (tmp_path / DIRECTORIES[0] / 'new.txt').write_bytes(b'new')
    assert owner.fingerprint(tmp_path) != before


def test_verification_source_identity_covers_ignored_fixture_state(tmp_path, monkeypatch):
    owner = transport()
    gate = importlib.import_module('tools.verify')
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / '.gitignore').write_text('fixtures/\n', encoding='ascii')
    subprocess.run(['git', '-C', str(tmp_path), 'add', '.gitignore'], check=True)
    subprocess.run(['git', '-C', str(tmp_path), '-c', 'user.name=Fixture test',
                    '-c', 'user.email=fixture@example.invalid', '-c', 'core.hooksPath=',
                    '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture root'], check=True)
    owner.prepare(tmp_path)
    monkeypatch.setattr(gate, 'ROOT', tmp_path)
    before = gate.source_identity()
    (tmp_path / next(iter(FILES))).write_bytes(b'changed outside Git inventory')
    after = gate.source_identity()
    assert before['commit'] == after['commit']
    assert before['source_sha256'] != after['source_sha256']


def test_standalone_corpus_replay_prepares_inputs_before_running(monkeypatch):
    owner = importlib.import_module('tools.corpus_replay')
    calls = []
    monkeypatch.setattr(owner, 'prepare_checkout_fixtures', lambda root: calls.append(root))

    @owner.corpus_routes(lambda *a: None)
    def ordinary(*args):
        assert calls == [ROOT]
        return 'original replay'

    assert ordinary({}, ROOT / 'fixtures/corpus/editing/split_gd') == 'original replay'


def test_verification_cli_imports_without_pythonpath():
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/verify.py'), '--help'],
                            cwd=ROOT, env=dict(os.environ, PYTHONPATH=''),
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'quick' in result.stdout and 'release' in result.stdout
