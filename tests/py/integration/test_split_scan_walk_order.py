"""Split scans retain native files-before-subdirectories order for any fs adapter."""
from types import SimpleNamespace

import pytest

from python.kernel.errors import AppError
from python.modules.editing.split_gd.app import call as gd_call
from python.modules.editing.split_py.app import call as py_call


@pytest.mark.parametrize('call,extension,tool', [
    (gd_call, 'gd', 'split_gd_scan'), (py_call, 'py', 'split_scan'),
])
@pytest.mark.parametrize('prefix', ['', 'inner/'])
@pytest.mark.parametrize('listing', ['lexical', 'reverse', 'interleaved'])
def test_scan_order_is_native_and_does_not_read_denied_neighbors(call, extension, tool, prefix, listing):
    donor = 'donor.' + extension
    ordered = ['b.txt', 'z.txt', 'a/note.txt', 'a/deep/ref.txt', 'b/note.txt']
    files = {prefix + name: (donor + '\n').encode() for name in ordered}
    files.update({prefix + 'plugin.cfg': b'[plugin]\n',
                  prefix + donor: b'extends Node\n' if extension == 'gd' else b'# donor\n',
                  prefix + '.godot/ignored.txt': b'never read',
                  prefix + 'node_modules/ignored.txt': b'never read',
                  prefix + 'c/private.txt': b'never read'})
    if prefix:
        files['outside.txt'] = b'never read'
    paths = sorted(files)
    if listing == 'reverse':
        paths.reverse()
    elif listing == 'interleaved':
        paths = paths[::2] + paths[1::2]
    original = paths[:]
    reads = []

    def read_raw(path):
        assert path.startswith(prefix) and path in files
        assert '/ignored.txt' not in path and not path.endswith('private.txt')
        reads.append(path)
        return files[path]

    fs = SimpleNamespace(is_file=lambda path: path in files,
                         list_files=lambda: paths, read_raw=read_raw)
    policy = SimpleNamespace(deny_reason=lambda path: 'private' if path.endswith('private.txt') else '')
    context = SimpleNamespace(port=lambda name: fs, path_policy=policy)
    answer = call(tool, {'path': 'res://' + prefix + donor}, context)

    assert [row['file'] for row in answer['occurrences']] == ordered
    assert reads == [prefix + name for name in [donor, 'b.txt', 'plugin.cfg', 'z.txt',
                                               'a/note.txt', 'a/deep/ref.txt', 'b/note.txt']]
    assert paths == original


@pytest.mark.parametrize('call,extension,tool', [
    (gd_call, 'gd', 'split_gd_scan'), (py_call, 'py', 'split_scan'),
])
@pytest.mark.parametrize('root', [None, '', 'addons/inner/'])
def test_nearest_plugin_bounds_scan_and_unreadable_neighbor_is_skipped(call, extension, tool, root):
    donor = 'addons/inner/src/donor.' + extension
    files = {donor: b'extends Node\n' if extension == 'gd' else b'pass\n',
             'addons/inner/bad.txt': b'unreadable', 'addons/inner/local.txt': donor.encode(),
             'outside.txt': donor.encode()}
    if root is not None:
        files['plugin.cfg'] = files[root + 'plugin.cfg'] = b'[plugin]\n'
    reads = []

    def read(path):
        reads.append(path)
        if path.endswith('bad.txt'):
            raise OSError('missing during scan')
        return files[path]

    fs = SimpleNamespace(is_file=files.__contains__, list_files=lambda: list(files), read_raw=read)
    ctx = SimpleNamespace(port=lambda name: fs, path_policy=SimpleNamespace(deny_reason=lambda path: ''))
    args = {'path': 'res://' + donor}
    if root is None:
        with pytest.raises(AppError, match='plugin.cfg') as exc:
            call(tool, args, ctx)
        assert exc.value.kind == 'invalid_input' and reads == []
        return
    result = call(tool, args, ctx)
    expected = ['local.txt'] if root else ['outside.txt', 'addons/inner/local.txt']
    assert [item['file'] for item in result['occurrences']] == expected
    assert reads.count(donor) == 1 and 'addons/inner/bad.txt' in reads
    assert all(path.startswith(root) for path in reads)
