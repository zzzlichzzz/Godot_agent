"""Restore captured inputs that Git cannot represent, without changing evidence.

The byte/hash pairs already occur in frozen source manifests. The two
empty directories are occupied-target inputs of the original split corpora.
Only these fixed paths are prepared; existing conflicts and links are refused.
"""

import hashlib
import os
from pathlib import Path, PurePosixPath
import stat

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


def _path(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or '..' in relative.parts or relative.parts[0] != 'fixtures':
        raise ValueError('invalid checkout fixture path: ' + name)
    path = Path(root)
    for index, part in enumerate(relative.parts):
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('checkout fixture link refused: ' + str(path))
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise ValueError('checkout fixture parent is not a directory: ' + str(path))
    return path


def _state(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return b'missing'
    if stat.S_ISREG(info.st_mode):
        return b'file\0' + hashlib.sha256(path.read_bytes()).digest()
    if stat.S_ISDIR(info.st_mode):
        return b'directory\0' + b'\0'.join(sorted(os.fsencode(p.name) for p in path.iterdir()))
    raise ValueError('unsupported checkout fixture type: ' + str(path))


def prepare(root):
    """Preflight every existing input, then create only missing captured inputs."""
    missing = []
    for name in (*FILES, *DIRECTORIES):
        path = _path(root, name)
        state = _state(path)
        if name in FILES:
            raw, sha = FILES[name]
            if hashlib.sha256(raw).hexdigest() != sha:
                raise ValueError('checkout fixture payload/hash conflict: ' + name)
            expected = b'file\0' + bytes.fromhex(sha)
        else:
            expected = b'directory\0'
        if state == b'missing':
            missing.append((name, path))
        elif state != expected:
            raise ValueError('checkout fixture conflicts with captured input: ' + name)
    for name, path in missing:
        _path(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        if name in FILES:
            with path.open('xb') as stream:
                stream.write(FILES[name][0])
        else:
            path.mkdir()


def fingerprint(root):
    """Include ignored bytes and topology in verification's before/after identity.

    Never materialize here: deletion or corruption during a gate must be visible.
    """
    digest = hashlib.sha256()
    for name in sorted((*FILES, *DIRECTORIES)):
        digest.update(name.encode('utf-8') + b'\0' + _state(_path(root, name)) + b'\0')
    return digest.digest()
